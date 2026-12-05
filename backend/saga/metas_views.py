# saga/metas_views.py
import logging
from collections import defaultdict
from decimal import Decimal

from django.conf import settings
from django.db.models import Count, Q, Sum
from django.db.models.functions import ExtractMonth
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.response import Response

from .legacy_helpers import get_afianzadoras
from .metas_serializers import LegacyNoDisponible, MetaConversionSerializer
from .models import MetaConversion, Tramite

logger = logging.getLogger(__name__)

# Movimientos que cuentan como venta en el dashboard.
# TODO: moverlos a configuración (flag en Movimiento / Estatus) y reutilizarlos allá.
MOVIMIENTOS_VENTA = [21, 5, 24, 22, 17]
# Anulación: no suma en ninguna cifra del dashboard. En el Excel el trámite sí aparece,
# pero con prima 0 para que no afecte las sumas.
MOVIMIENTOS_ANULACION = [4]
ESTATUS_EXCLUIDOS = [4]


def agentes_excluidos():
    """
    Nombres de agente (Tramite.agente_nombre) que se ignoran en todas las cifras.
    Se define en settings.py:  SAGA_AGENTES_EXCLUIDOS = ['RBG-PP']

    Va por nombre y no por ID: en los datos varios agentes comparten el mismo agente_id.
    """
    nombres = (str(n).strip() for n in getattr(settings, 'SAGA_AGENTES_EXCLUIDOS', []))
    return [n for n in nombres if n]


def excluir_agentes(qs, prefijo=''):
    """
    Quita de un queryset los trámites de los agentes ignorados. La comparación es exacta
    (no distingue mayúsculas): 'RBG-PP' no afecta a 'RBG' ni a 'RBG (FELIPE)'.
    Los trámites sin agente se conservan. Para compromisos usa prefijo='tramite__'.
    """
    excluidos = agentes_excluidos()
    if not excluidos:
        return qs
    condicion = Q()
    for nombre in excluidos:
        condicion |= Q(**{f'{prefijo}agente_nombre__iexact': nombre})
    return qs.exclude(condicion)


def tramites_para_ventas(anio=None, incluir_anulaciones=False, movimientos=None):
    """
    Trámites que cuentan como venta. Con `anio` se limita por fecha_termino;
    sin él se devuelve todo el universo (lo usa la cobranza, que es una foto de hoy).
    `incluir_anulaciones` solo lo usa el Excel, para listar esos trámites (con prima 0).
    `movimientos` reemplaza la lista de movimientos de venta (lo usa el reporte de comisiones,
    que trabaja con los movimientos que se parametrizaron); el resto de las reglas se mantiene.
    """
    if movimientos is None:
        movimientos = MOVIMIENTOS_VENTA + (MOVIMIENTOS_ANULACION if incluir_anulaciones else [])
    qs = Tramite.objects.filter(
        Q(programa_proveedores=False) | Q(programa_proveedores__isnull=True),
        movimiento_id__in=movimientos,
    ).exclude(estatus_id__in=ESTATUS_EXCLUIDOS)
    if anio is not None:
        qs = qs.filter(fecha_termino__year=anio)
    return excluir_agentes(qs)


class SoloAdminEscribe(BasePermission):
    """Cualquier usuario autenticado consulta; solo staff crea/modifica/borra."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        return request.method in SAFE_METHODS or user.is_staff


def _parse_anio(request):
    raw = request.query_params.get('anio')
    if raw is None:
        return timezone.localdate().year
    try:
        anio = int(raw)
    except ValueError:
        raise ValidationError({'anio': 'Debe ser un número entero.'})
    if not 2000 <= anio <= 2100:
        raise ValidationError({'anio': 'Año fuera de rango.'})
    return anio


def calcular_avance(metas, anio):
    """
    Avance de cada meta de conversión: prima de sus subramos (tipos de fianza) × % configurado.
    Los meses que la meta marca con multiplicador (p. ej. ×2) cuentan multiplicados; los demás ×1. El mes es el de
    la fecha de término, igual que en el resto del dashboard. Las cifras reales de venta no se alteran.
    Fuente única del cálculo: la usan /metas-conversion/avance/ y el dashboard.
    `metas` debe traer prefetch_related('tipos__tipo_fianza__ramo', 'meses').
    """
    if not metas:
        return []

    filas = (
        tramites_para_ventas(anio)
        .filter(afianzadora_id__in=[m.afianzadora_id for m in metas])
        .annotate(mes=ExtractMonth('fecha_termino'))
        .values('afianzadora_id', 'tipo_fianza_id', 'mes')
        .annotate(prima=Sum('prima_total'))
        .order_by()
    )
    # (afianzadora, subramo) -> {mes: prima}
    primas = defaultdict(dict)
    for f in filas:
        primas[(f['afianzadora_id'], f['tipo_fianza_id'])][f['mes']] = f['prima'] or Decimal('0')

    uno = Decimal('1')
    resultado = []
    for meta in metas:
        factores = {m.mes: m.factor for m in meta.meses.all()}
        total = Decimal('0')
        ajuste_total = Decimal('0')
        desglose = []
        for mt in meta.tipos.all():
            por_mes = primas.get((meta.afianzadora_id, mt.tipo_fianza_id), {})
            bruta = sum(por_mes.values(), Decimal('0'))
            ponderada = sum((prima * factores.get(mes, uno) for mes, prima in por_mes.items()), Decimal('0'))
            base = (bruta * mt.porcentaje / Decimal('100')).quantize(Decimal('0.01'))          # sin multiplicadores
            aceptada = (ponderada * mt.porcentaje / Decimal('100')).quantize(Decimal('0.01'))   # con multiplicadores
            total += aceptada
            ajuste_total += aceptada - base
            desglose.append({
                'tipo_fianza': mt.tipo_fianza_id,
                'tipo_nombre': mt.tipo_fianza.nombre,
                'ramo_id': mt.tipo_fianza.ramo_id,
                'ramo_nombre': mt.tipo_fianza.ramo.nombre,
                'porcentaje': float(mt.porcentaje),
                'prima': float(bruta),
                'prima_aceptada': float(aceptada),
                'ajuste_meses': float(aceptada - base),
            })

        cumplimiento = (total / meta.meta_conversion * 100).quantize(Decimal('0.01'))
        resultado.append({
            'meta_conversion_id': meta.id,
            'afianzadora_id': meta.afianzadora_id,
            'afianzadora_nombre': meta.afianzadora_nombre,
            'meta_conversion': float(meta.meta_conversion),
            'total_aceptado': float(total),
            'porcentaje_cumplimiento': float(cumplimiento),
            'faltante': float(max(meta.meta_conversion - total, Decimal('0'))),
            'tipos': desglose,
            # Meses con multiplicador y cuánto aportan (o restan) al avance respecto a contarlos ×1
            'meses': [{'mes': m.mes, 'factor': float(m.factor)} for m in meta.meses.all() if m.factor != uno],
            'ajuste_meses': float(ajuste_total),
            # Prima de trámites sin tipo_fianza (sin subramo): no se puede asignar a ninguno
            # y no entra en el total. Se reporta para que no se pierda en silencio.
            'prima_sin_ramo': float(sum(primas.get((meta.afianzadora_id, None), {}).values(), Decimal('0'))),
        })
    return resultado


class MetaConversionViewSet(viewsets.ModelViewSet):
    """
    CRUD de metas de conversión + dos consultas para la pestaña de catálogos y el dashboard.

    GET  /api/metas-conversion/afianzadoras/?anio=2026  -> afianzadoras legacy + estado de su meta
    GET  /api/metas-conversion/avance/?anio=2026        -> total aceptado vs meta (acepta afianzadora_id)
    """
    queryset = MetaConversion.objects.prefetch_related('tipos__tipo_fianza__ramo', 'meses')
    serializer_class = MetaConversionSerializer
    permission_classes = [SoloAdminEscribe]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['afianzadora_id', 'anio']

    def perform_create(self, serializer):
        serializer.save(creado_por=self.request.user.get_username())

    @action(detail=False, methods=['get'])
    def afianzadoras(self, request):
        anio = _parse_anio(request)

        try:
            legacy = get_afianzadoras()
        except Exception:
            logger.exception('Error leyendo afianzadoras de la BD legacy')
            raise LegacyNoDisponible()

        metas = {
            m.afianzadora_id: m
            for m in MetaConversion.objects.filter(anio=anio).annotate(total_tipos=Count('tipos'))
        }

        data = []
        for afi in legacy:
            m = metas.get(afi['id'])
            data.append({
                'id': afi['id'],
                'nombre': afi['nombre'],
                'meta_general': float(afi['meta_general'] or 0),
                'configurada': m is not None,
                'meta_conversion_id': m.id if m else None,
                'meta_conversion': float(m.meta_conversion) if m else None,
                'total_tipos': m.total_tipos if m else 0,
            })
        return Response({'anio': anio, 'afianzadoras': data})

    @action(detail=False, methods=['get'])
    def avance(self, request):
        anio = _parse_anio(request)

        metas = MetaConversion.objects.filter(anio=anio).prefetch_related('tipos__tipo_fianza__ramo', 'meses')
        afi_param = request.query_params.get('afianzadora_id')
        if afi_param:
            try:
                metas = metas.filter(afianzadora_id=int(afi_param))
            except ValueError:
                raise ValidationError({'afianzadora_id': 'Debe ser un número entero.'})
        metas = list(metas.order_by('afianzadora_nombre'))

        return Response({'anio': anio, 'afianzadoras': calcular_avance(metas, anio)})