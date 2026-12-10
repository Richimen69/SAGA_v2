# rpp/views.py
import logging
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Count, ProtectedError, Sum
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .correo import ErrorEnvioCorreo, enviar_factura, enviar_lote
from .models import (ConfiguracionCorreoRPP, ParametrosFiscalesRPP, AfianzadoraRPP, CostoMunicipioRPP, EstadoRPP, MunicipioRPP, OficinaRPP,
                     LoteRPP, TiempoEntregaRPP, TipoTramiteRPP, TramiteRPP)
from .permissions import SoloAdminEscribe
from .precios import calcular_precio, desglose_fiscal, tasas_actuales
from .serializers import (ConfiguracionCorreoRPPSerializer, ParametrosFiscalesRPPSerializer, AfianzadoraRPPSerializer, LoteRPPSerializer, CostoMunicipioRPPSerializer, EstadoRPPSerializer,
                          MunicipioRPPSerializer, OficinaRPPSerializer, TiempoEntregaRPPSerializer, TipoTramiteRPPSerializer,
                          TramiteRPPSerializer)
from .validadores import validar_pdf, validar_pdf_o_imagen, validar_xml

logger = logging.getLogger(__name__)


try:  # solo existe si el proyecto usa S3/R2
    from botocore.exceptions import BotoCoreError, ClientError
    _ERRORES_STORAGE = (BotoCoreError, ClientError, OSError)
except ImportError:  # pragma: no cover
    _ERRORES_STORAGE = (OSError,)


class ErrorAlmacenamiento(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = 'No se pudo guardar el archivo en el almacenamiento. Intenta de nuevo o avisa a sistemas.'
    default_code = 'storage_error'


def _guardar(fn):
    """Ejecuta un guardado con archivos; un fallo del storage (credenciales, bucket, red) = 503 claro, no 500."""
    try:
        with transaction.atomic():  # punto de guardado: si el storage falla, la transacción externa sigue sana
            return fn()
    except _ERRORES_STORAGE as exc:
        logger.exception('Falló el guardado de archivos del RPP')
        raise ErrorAlmacenamiento(f'No se pudo guardar el archivo en el almacenamiento ({type(exc).__name__}). '
                                  'Avisa a sistemas: revisa las credenciales y el bucket de R2.') from exc


class PaginacionTramites(PageNumberPagination):
    page_size = 25
    page_size_query_param = 'page_size'
    max_page_size = 200


class _CatalogoViewSet(viewsets.ModelViewSet):
    """Los catálogos son chicos y los selects del formulario necesitan la lista completa: sin paginar."""
    permission_classes = [SoloAdminEscribe]
    pagination_class = None

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response({'detail': 'No se puede eliminar: tiene trámites asociados. Desactívalo.'},
                            status=status.HTTP_409_CONFLICT)


class AfianzadoraRPPViewSet(_CatalogoViewSet):
    queryset = AfianzadoraRPP.objects.prefetch_related('oficinas')
    serializer_class = AfianzadoraRPPSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ['activo', 'es_local']
    search_fields = ['nombre']


class OficinaRPPViewSet(_CatalogoViewSet):
    """Cualquier usuario autenticado puede AGREGAR una oficina faltante; el resto es solo del staff."""
    queryset = OficinaRPP.objects.select_related('afianzadora')
    serializer_class = OficinaRPPSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['afianzadora', 'activo']

    def get_permissions(self):
        if self.action == 'create':
            return [IsAuthenticated()]
        return super().get_permissions()


class TipoTramiteRPPViewSet(_CatalogoViewSet):
    queryset = TipoTramiteRPP.objects.prefetch_related('tiempos_entrega', 'costos_municipio')
    serializer_class = TipoTramiteRPPSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['activo']


class TiempoEntregaRPPViewSet(_CatalogoViewSet):
    queryset = TiempoEntregaRPP.objects.select_related('tipo_tramite')
    serializer_class = TiempoEntregaRPPSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['tipo_tramite', 'activo']


class CostoMunicipioRPPViewSet(_CatalogoViewSet):
    queryset = CostoMunicipioRPP.objects.select_related('tipo_tramite', 'municipio__estado')
    serializer_class = CostoMunicipioRPPSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['tipo_tramite', 'municipio']


class EstadoRPPViewSet(_CatalogoViewSet):
    queryset = EstadoRPP.objects.prefetch_related('municipios')
    serializer_class = EstadoRPPSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['activo']


class MunicipioRPPViewSet(_CatalogoViewSet):
    """
    Cualquier usuario autenticado puede AGREGAR un municipio faltante (para no frenar un trámite);
    editar, borrar y la carga masiva son solo del staff.
    """
    queryset = MunicipioRPP.objects.select_related('estado')
    serializer_class = MunicipioRPPSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['estado']

    def get_permissions(self):
        if self.action == 'create':
            return [IsAuthenticated()]
        return super().get_permissions()

    @action(detail=False, methods=['post'], url_path='carga-masiva')
    def carga_masiva(self, request):
        """POST {estado: id, nombres: ["Zapopan", ...]} → crea los que falten."""
        try:
            estado = EstadoRPP.objects.get(pk=request.data.get('estado'))
        except (EstadoRPP.DoesNotExist, ValueError, TypeError):
            raise ValidationError({'estado': 'Estado inválido.'})
        nombres = request.data.get('nombres') or []
        if not isinstance(nombres, list):
            raise ValidationError({'nombres': 'Debe ser una lista.'})
        limpios = {}  # sin distinguir mayúsculas; gana la primera escritura
        for n in nombres:
            n = ' '.join(str(n).split())
            if n:
                limpios.setdefault(n.lower(), n)
        existentes = {m.nombre.lower() for m in estado.municipios.all()}
        nuevos = sorted(n for k, n in limpios.items() if k not in existentes)
        MunicipioRPP.objects.bulk_create([MunicipioRPP(estado=estado, nombre=n) for n in nuevos])
        return Response({'creados': len(nuevos), 'ya_existian': len(limpios) - len(nuevos)},
                        status=status.HTTP_201_CREATED)


class TramiteRPPViewSet(viewsets.ModelViewSet):
    queryset = TramiteRPP.objects.select_related(
        'afianzadora', 'tipo_tramite', 'tiempo_entrega', 'estado', 'municipio', 'oficina', 'lote')
    serializer_class = TramiteRPPSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    pagination_class = PaginacionTramites  # respuesta: {count, next, previous, results}
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields = ['estatus', 'afianzadora', 'tipo_tramite', 'estado', 'municipio', 'lote']
    search_fields = ['folio_registral', 'nombre_cliente']

    def destroy(self, request, *args, **kwargs):
        t = self.get_object()
        if t.estatus != TramiteRPP.EN_PROCESO or t.lote_id:
            return Response({'detail': 'Solo se puede eliminar un trámite En proceso que no se ha enviado.'},
                            status=status.HTTP_409_CONFLICT)
        return super().destroy(request, *args, **kwargs)

    def perform_create(self, serializer):
        _guardar(serializer.save)

    def perform_update(self, serializer):
        _guardar(serializer.save)

    # ---------- Cotizador ----------
    @action(detail=False, methods=['get'])
    def cotizar(self, request):
        """GET ?tipo_tramite=&tiempo_entrega=&municipio=(id, opcional) → desglose para el formulario."""
        try:
            tipo = TipoTramiteRPP.objects.get(pk=request.query_params.get('tipo_tramite'))
            tiempo = TiempoEntregaRPP.objects.get(pk=request.query_params.get('tiempo_entrega'),
                                                  tipo_tramite=tipo)
        except (TipoTramiteRPP.DoesNotExist, TiempoEntregaRPP.DoesNotExist, ValueError, TypeError):
            raise ValidationError('Trámite o tiempo de entrega inválido.')
        municipio = None
        if request.query_params.get('municipio'):
            try:
                municipio = MunicipioRPP.objects.get(pk=request.query_params['municipio'])
            except (MunicipioRPP.DoesNotExist, ValueError):
                raise ValidationError('Municipio inválido.')
        p = calcular_precio(tipo, tiempo, municipio)
        return Response({k: (str(v) if isinstance(v, Decimal) else v) for k, v in p.items()})

    @action(detail=False, methods=['get'])
    def totales(self, request):
        """GET ?ids=1,2,3 → bruto, IVA, retenciones y neto de esos trámites como UNA factura (un lote)."""
        try:
            ids = [int(i) for i in request.query_params.get('ids', '').split(',') if i]
        except ValueError:
            raise ValidationError('ids inválidos.')
        suma = sum((t.total for t in TramiteRPP.objects.filter(pk__in=ids)), Decimal('0'))
        return Response({k: str(x) for k, x in desglose_fiscal(suma).items()})

    # ---------- Resumen para los tiles de la lista ----------
    @action(detail=False, methods=['get'])
    def resumen(self, request):
        """Conteo y total por estatus, respetando búsqueda/afianzadora/etc. (no el filtro de estatus)."""
        params = request.query_params.copy()
        params.pop('estatus', None)
        request._request.GET = params  # el FilterSet lee query_params; así ignora 'estatus'
        qs = self.filter_queryset(self.get_queryset())
        filas = {r['estatus']: r for r in qs.order_by().values('estatus').annotate(n=Count('id'), total=Sum('total'))}
        cent = Decimal('0.01')
        out = {e: {'count': filas.get(e, {}).get('n', 0),
                   'total': str(Decimal(filas.get(e, {}).get('total') or 0).quantize(cent))}
               for e, _ in TramiteRPP.ESTATUS_CHOICES}
        out['TODOS'] = {'count': sum(v['count'] for v in out.values()),
                        'total': str(sum(Decimal(v['total']) for v in out.values()).quantize(cent))}
        return Response(out)


def _archivo(request, campo, validador, requerido=True):
    f = request.FILES.get(campo)
    if f is None:
        if requerido:
            raise ValidationError({campo: 'Este archivo es obligatorio.'})
        return None
    validador(f, campo)
    return f


class LoteRPPViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Envío por lote. Un lote agrupa trámites En proceso de UNA afianzadora: un correo, el certificado
    de cada trámite y una sola factura (PDF+XML). Un comprobante de pago cierra todo el lote.
    """
    queryset = LoteRPP.objects.select_related('afianzadora').prefetch_related('tramites')
    serializer_class = LoteRPPSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    pagination_class = PaginacionTramites
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['estatus', 'afianzadora']

    def _responder(self, lote, http=status.HTTP_200_OK, extra=None):
        lote = self.get_queryset().get(pk=lote.pk)
        return Response({**(extra or {}), 'data': self.get_serializer(lote).data}, status=http)

    @staticmethod
    def _marcar(lote, estatus, terminado=None):
        """Cambia el estatus de cada trámite con save() (así queda en el historial)."""
        for t in lote.tramites.all():
            t.estatus = estatus
            if terminado:
                t.fecha_terminado = terminado
            t.save()

    def _enviar_y_avanzar(self, lote, avanzar):
        """
        Envía el/los correos; solo si salen bien cambia el estatus (siempre a En espera de pago: ahora
        TODOS los lotes, locales o no, cierran con un comprobante). Si la afianzadora tiene los correos
        deshabilitados no se envía nada y el flujo avanza igual. Si falla, conserva los archivos.
        """
        ahora = timezone.now()
        if lote.afianzadora.envia_correo:
            try:
                destino = enviar_lote(lote)
                if lote.afianzadora.es_local and lote.correo_factura:
                    enviar_factura(lote)
            except ErrorEnvioCorreo as exc:
                lote.error_envio = str(exc)
                lote.save(update_fields=['error_envio'])
                return self._responder(
                    lote, status.HTTP_502_BAD_GATEWAY,
                    {'detail': f'Los archivos se guardaron pero el correo NO se envió. {exc} '
                               'Usa «Reenviar correo» cuando se resuelva.'})
            lote.correo_enviado_a = destino
            lote.fecha_envio_correo = ahora
        lote.error_envio = ''
        if avanzar:
            lote.estatus = LoteRPP.EN_ESPERA_PAGO
            self._marcar(lote, TramiteRPP.EN_ESPERA_PAGO)
        lote.save()
        return self._responder(lote)

    @action(detail=False, methods=['post'])
    def enviar(self, request):
        """
        multipart: tramites=<id> (repetido), certificado_<id>=<pdf> por trámite y una sola factura
        (factura_pdf + factura_xml) para todo el lote: obligatoria si la afianzadora no es local; en las
        locales es opcional y, si se manda, exige correo_factura (a quién se le envía). Todos quedan
        En espera de pago.
        """
        try:
            ids = sorted({int(i) for i in request.data.getlist('tramites')})
        except (ValueError, TypeError, AttributeError):
            raise ValidationError({'tramites': 'Lista de trámites inválida.'})
        if not ids:
            raise ValidationError({'tramites': 'Elige al menos un trámite.'})

        with transaction.atomic():
            tramites = list(TramiteRPP.objects.select_for_update()
                            .select_related('afianzadora').filter(pk__in=ids))
            if len(tramites) != len(ids):
                raise ValidationError({'tramites': 'Algún trámite no existe.'})
            malos = [t.folio_registral for t in tramites if t.estatus != TramiteRPP.EN_PROCESO or t.lote_id]
            if malos:
                raise ValidationError({'tramites': 'Ya enviados o no están En proceso: ' + ', '.join(malos)})
            afianzadoras = {t.afianzadora_id for t in tramites}
            if len(afianzadoras) != 1:
                raise ValidationError({'tramites': 'Todos los trámites del lote deben ser de la misma afianzadora.'})
            afianzadora = tramites[0].afianzadora

            certs = {}
            for t in tramites:
                f = request.FILES.get(f'certificado_{t.pk}')
                if f is None:
                    raise ValidationError({f'certificado_{t.pk}': f'Falta el certificado del folio {t.folio_registral}.'})
                validar_pdf(f, f'certificado_{t.pk}')
                certs[t.pk] = f
            fpdf = fxml = None
            correo_factura = ''
            if not afianzadora.es_local:
                fpdf = _archivo(request, 'factura_pdf', validar_pdf)
                fxml = _archivo(request, 'factura_xml', validar_xml)
            elif any(k in request.FILES for k in ('factura_pdf', 'factura_xml')) or request.data.get('correo_factura'):
                # Local con factura (opcional): hay que decir a quién se manda
                fpdf = _archivo(request, 'factura_pdf', validar_pdf)
                fxml = _archivo(request, 'factura_xml', validar_xml)
                correo_factura = (request.data.get('correo_factura') or '').strip()
                try:
                    validate_email(correo_factura)
                except DjangoValidationError:
                    raise ValidationError({'correo_factura': 'Escribe un correo válido para enviar la factura.'})

            def guardar():
                iva, isr, riva = tasas_actuales()   # la factura se calcula con las tasas vigentes al enviar
                lote = LoteRPP.objects.create(afianzadora=afianzadora, creado_por=request.user,
                                              tasa_iva=iva, tasa_ret_isr=isr, tasa_ret_iva=riva)
                if fpdf is not None:
                    lote.factura_pdf, lote.factura_xml, lote.correo_factura = fpdf, fxml, correo_factura
                    lote.save()
                for t in tramites:
                    t.lote = lote
                    t.certificado = certs[t.pk]
                    t.save()
                return lote

            lote = _guardar(guardar)
        # fuera de la transacción: los archivos ya quedaron; el correo puede fallar sin perderlos
        return self._enviar_y_avanzar(lote, avanzar=True)

    @action(detail=True, methods=['post'], url_path='reenviar-correo')
    def reenviar_correo(self, request, pk=None):
        """Envío pendiente → envía y avanza. En espera de pago / Terminado → reenvía sin cambiar estatus."""
        lote = self.get_object()
        if not lote.afianzadora.envia_correo:
            raise ValidationError('Esta afianzadora tiene los correos deshabilitados.')
        return self._enviar_y_avanzar(lote, avanzar=lote.estatus == LoteRPP.ENVIO_PENDIENTE)

    @action(detail=True, methods=['post'])
    def cancelar(self, request, pk=None):
        """Solo un lote con envío pendiente: libera los trámites y borra sus archivos para reintentar."""
        lote = self.get_object()
        if lote.estatus != LoteRPP.ENVIO_PENDIENTE:
            raise ValidationError('Solo se puede cancelar un lote cuyo correo no se ha enviado.')
        with transaction.atomic():
            for t in lote.tramites.all():
                if t.certificado:
                    t.certificado.delete(save=False)
                t.certificado = None
                t.lote = None
                t.save()
            for campo in ('factura_pdf', 'factura_xml'):
                f = getattr(lote, campo)
                if f:
                    f.delete(save=False)
            lote.delete()
        return Response({'detail': 'Lote cancelado: los trámites quedaron libres para enviarse de nuevo.'})

    @action(detail=True, methods=['post'], url_path='subir-comprobante')
    def subir_comprobante(self, request, pk=None):
        """En espera de pago → Terminado (el lote y todos sus trámites). Aplica a todos los lotes, locales o no."""
        lote = self.get_object()
        if lote.estatus != LoteRPP.EN_ESPERA_PAGO:
            raise ValidationError('El comprobante solo se sube cuando el lote está En espera de pago.')
        lote.comprobante_pago = _archivo(request, 'comprobante_pago', validar_pdf_o_imagen)
        ahora = timezone.now()
        lote.estatus, lote.fecha_terminado = LoteRPP.TERMINADO, ahora

        def guardar():
            lote.save()
            self._marcar(lote, TramiteRPP.TERMINADO, ahora)

        _guardar(guardar)
        return self._responder(lote)


class ParametrosFiscalesRPPView(APIView):
    """GET (cualquier usuario autenticado) / PUT-PATCH (solo staff): parámetros de la fórmula de honorarios."""
    permission_classes = [SoloAdminEscribe]

    def get(self, request):
        return Response(ParametrosFiscalesRPPSerializer(ParametrosFiscalesRPP.actual()).data)

    def put(self, request):
        ser = ParametrosFiscalesRPPSerializer(ParametrosFiscalesRPP.actual(), data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)

    patch = put


class ConfiguracionCorreoRPPView(APIView):
    """GET (autenticados) / PUT-PATCH (solo staff): remitente, Reply-To, BCC y firma HTML de los correos."""
    permission_classes = [SoloAdminEscribe]

    def get(self, request):
        return Response(ConfiguracionCorreoRPPSerializer(ConfiguracionCorreoRPP.actual()).data)

    def put(self, request):
        ser = ConfiguracionCorreoRPPSerializer(ConfiguracionCorreoRPP.actual(), data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)

    patch = put
