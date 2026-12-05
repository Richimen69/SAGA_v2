# saga/reporte_compromisos.py
"""
Reporte de compromisos: los registros de seguimiento de cada trámite (por documentos, de pago...), uno por
renglón, con su persona, vencimiento, cumplimiento y aceptación del cliente.

Estado de cada compromiso:
  cumplido    ya se marcó como completado
  vencido     pendiente y su fecha de vencimiento ya pasó
  por_vencer  pendiente y vence hoy o en los próximos DIAS_POR_VENCER días
  vigente     pendiente y vence después
(`pendiente` como filtro agrupa vencido + por_vencer + vigente.)

Igual que el dashboard, no cuenta los trámites de agentes ignorados ni las anulaciones.
Nunca se exponen el token ni la IP de aceptación.
"""
from datetime import date

from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .metas_views import MOVIMIENTOS_ANULACION, excluir_agentes
from .models import Compromiso

DIAS_POR_VENCER = 7
MAX_REPORTE_COMPROMISOS = 5000
ESTADOS = ('vencido', 'por_vencer', 'vigente', 'cumplido')
FILTROS_ESTADO = ESTADOS + ('pendiente',)
SIN_TIPO = 'SIN_TIPO'
TIPOS_FILTRO = (Compromiso.TIPO_DOCUMENTOS, Compromiso.TIPO_PAGO, SIN_TIPO)
CATEGORIAS = tuple(valor for valor, _ in Compromiso.CATEGORIA_CHOICES)
ACEPTACIONES = {'no_solicitada': '', 'pendiente': 'PENDIENTE', 'aceptado': 'ACEPTADO'}
CLAVE_ACEPTACION = {valor: clave for clave, valor in ACEPTACIONES.items()}


def estado_compromiso(completado, vence, hoy):
    if completado:
        return 'cumplido'
    dias = (vence - hoy).days
    if dias < 0:
        return 'vencido'
    return 'por_vencer' if dias <= DIAS_POR_VENCER else 'vigente'


def _fecha_local(momento):
    """DateTime guardado en UTC -> fecha local (AAAA-MM-DD), o None."""
    if momento is None:
        return None
    if timezone.is_aware(momento):
        momento = timezone.localtime(momento)
    return momento.date().isoformat()


def _iso(fecha):
    return fecha.isoformat() if fecha else None


def reporte_compromisos(hoy, afianzadora_id=None, estado=None, tipo=None, categoria=None,
                        aceptacion=None, desde=None, hasta=None):
    """
    `desde`/`hasta` (opcionales) filtran por la fecha de vencimiento del compromiso. `estado` filtra el listado,
    pero `por_estado` siempre cuenta todos los de los demás filtros, para tener el panorama completo.
    """
    qs = excluir_agentes(
        Compromiso.objects.exclude(tramite__movimiento_id__in=MOVIMIENTOS_ANULACION), prefijo='tramite__'
    )
    if afianzadora_id:
        qs = qs.filter(tramite__afianzadora_id=afianzadora_id)
    if tipo:
        qs = qs.filter(tipo_compromiso='' if tipo == SIN_TIPO else tipo)
    if categoria:
        qs = qs.filter(categoria=categoria)
    if aceptacion:
        qs = qs.filter(aceptacion_estado=ACEPTACIONES[aceptacion])
    if desde:
        qs = qs.filter(fecha_vencimiento__gte=desde)
    if hasta:
        qs = qs.filter(fecha_vencimiento__lte=hasta)

    etiquetas_tipo = dict(Compromiso.TIPOS)
    etiquetas_aceptacion = dict(Compromiso.ACEPTACION_ESTADOS)

    filas = []
    for c in qs.values(
        'id', 'tramite_id', 'tramite__folio', 'tramite__numero_fianza', 'tramite__cliente_nombre',
        'tramite__afianzadora_id', 'tramite__afianzadora_nombre', 'tramite__movimiento__nombre',
        'tramite__prima_total', 'tramite__estatus_pago',
        'tipo_compromiso', 'categoria', 'nombre_persona', 'observaciones', 'fecha_vencimiento',
        'completado', 'fecha_completado', 'completado_por', 'creado_por', 'fecha_creacion',
        'aceptacion_estado', 'email_cliente', 'fecha_envio_aceptacion', 'fecha_aceptacion',
    ):
        estado_fila = estado_compromiso(c['completado'], c['fecha_vencimiento'], hoy)
        filas.append({
            'id': c['id'],
            'tramite_id': c['tramite_id'],
            'folio': c['tramite__folio'] or 'S/F',
            'numero_fianza': c['tramite__numero_fianza'] or '',
            'cliente_nombre': c['tramite__cliente_nombre'] or 'Sin cliente',
            'afianzadora_id': c['tramite__afianzadora_id'],
            'afianzadora_nombre': c['tramite__afianzadora_nombre'] or '',
            'movimiento_nombre': c['tramite__movimiento__nombre'] or '',
            'prima_total': float(c['tramite__prima_total'] or 0),
            'estatus_pago': c['tramite__estatus_pago'] or '',
            'tipo': c['tipo_compromiso'] or '',
            'tipo_etiqueta': etiquetas_tipo.get(c['tipo_compromiso'], 'Sin tipo'),
            'categoria': c['categoria'] or '',
            'nombre_persona': c['nombre_persona'] or '',
            'observaciones': c['observaciones'] or '',
            'fecha_vencimiento': _iso(c['fecha_vencimiento']),
            'dias_para_vencer': None if estado_fila == 'cumplido' else (c['fecha_vencimiento'] - hoy).days,
            'estado': estado_fila,
            'completado': c['completado'],
            'fecha_completado': _iso(c['fecha_completado']),
            'completado_por': c['completado_por'] or '',
            'creado_por': c['creado_por'] or '',
            'fecha_creacion': _fecha_local(c['fecha_creacion']),
            'aceptacion': c['aceptacion_estado'] or '',
            'aceptacion_etiqueta': etiquetas_aceptacion.get(c['aceptacion_estado'] or '', 'No solicitada'),
            'email_cliente': c['email_cliente'] or '',
            'fecha_envio_aceptacion': _fecha_local(c['fecha_envio_aceptacion']),
            'fecha_aceptacion': _fecha_local(c['fecha_aceptacion']),
        })

    por_estado = {e: 0 for e in ESTADOS}
    for f in filas:
        por_estado[f['estado']] += 1

    if estado == 'pendiente':
        filas = [f for f in filas if f['estado'] != 'cumplido']
    elif estado:
        filas = [f for f in filas if f['estado'] == estado]

    # Pendientes primero (el que vence antes, arriba) y después los cumplidos (el más reciente, arriba)
    pendientes = sorted((f for f in filas if f['estado'] != 'cumplido'), key=lambda f: (f['fecha_vencimiento'], f['folio'], f['id']))
    cumplidos = sorted((f for f in filas if f['estado'] == 'cumplido'), key=lambda f: (f['fecha_completado'] or '', f['id']), reverse=True)
    filas = pendientes + cumplidos

    por_tipo = {t: 0 for t in TIPOS_FILTRO}
    por_aceptacion = {clave: 0 for clave in ACEPTACIONES}
    resumen = {}
    for f in filas:
        por_tipo[f['tipo'] or SIN_TIPO] += 1
        por_aceptacion[CLAVE_ACEPTACION[f['aceptacion']]] += 1
        r = resumen.setdefault(f['afianzadora_id'], {
            'afianzadora_id': f['afianzadora_id'], 'afianzadora_nombre': f['afianzadora_nombre'],
            'compromisos': 0, 'vencidos': 0, 'tramites': set(),
        })
        r['compromisos'] += 1
        r['vencidos'] += 1 if f['estado'] == 'vencido' else 0
        r['tramites'].add(f['tramite_id'])
    por_afianzadora = sorted(
        ({**r, 'tramites': len(r['tramites'])} for r in resumen.values()),
        key=lambda r: (-r['compromisos'], r['afianzadora_nombre']),
    )

    return {
        'corte': hoy.isoformat(),
        'filtros': {
            'afianzadora_id': afianzadora_id, 'estado': estado or None, 'tipo': tipo or None,
            'categoria': categoria or None, 'aceptacion': aceptacion or None,
            'desde': _iso(desde), 'hasta': _iso(hasta),
        },
        'dias_por_vencer': DIAS_POR_VENCER,
        'totales': {'compromisos': len(filas), 'tramites': len({f['tramite_id'] for f in filas})},
        'por_estado': por_estado,
        'por_tipo': por_tipo,
        'por_aceptacion': por_aceptacion,
        'por_afianzadora': por_afianzadora,
        'limite': MAX_REPORTE_COMPROMISOS,
        'truncado': len(filas) > MAX_REPORTE_COMPROMISOS,
        'filas': filas[:MAX_REPORTE_COMPROMISOS],
    }


def _parse_fecha(valor, campo):
    try:
        return date.fromisoformat(valor)
    except ValueError:
        raise ValidationError({campo: 'Fecha inválida; usa el formato AAAA-MM-DD.'})


def _opcion(params, nombre, validas):
    valor = params.get(nombre) or None
    if valor and valor not in validas:
        raise ValidationError({nombre: f'Debe ser uno de: {", ".join(validas)}.'})
    return valor


class ReporteCompromisosView(APIView):
    """
    GET /api/reportes/compromisos/?afianzadora_id=1&estado=pendiente&tipo=PAGO&categoria=CLIENTES-BC
        &aceptacion=pendiente&fecha_inicio=2026-01-01&fecha_fin=2026-03-31
    Todos los parámetros son opcionales (sin `estado` trae todos, incluidos los cumplidos).
      estado:     pendiente | vencido | por_vencer | vigente | cumplido
      tipo:       DOCUMENTOS | PAGO | SIN_TIPO
      categoria:  BC-AFIANZADORA | CLIENTES-AFIANZADORA | CLIENTES-BC
      aceptacion: no_solicitada | pendiente | aceptado
    fecha_inicio / fecha_fin filtran por la fecha de vencimiento del compromiso.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        params = request.query_params

        afianzadora_id = None
        if params.get('afianzadora_id'):
            try:
                afianzadora_id = int(params['afianzadora_id'])
            except ValueError:
                raise ValidationError({'afianzadora_id': 'Debe ser un número entero.'})

        estado = _opcion(params, 'estado', FILTROS_ESTADO)
        tipo = _opcion(params, 'tipo', TIPOS_FILTRO)
        categoria = _opcion(params, 'categoria', CATEGORIAS)
        aceptacion = _opcion(params, 'aceptacion', tuple(ACEPTACIONES))

        desde = _parse_fecha(params['fecha_inicio'], 'fecha_inicio') if params.get('fecha_inicio') else None
        hasta = _parse_fecha(params['fecha_fin'], 'fecha_fin') if params.get('fecha_fin') else None
        if desde and hasta and desde > hasta:
            raise ValidationError({'fecha_fin': 'La fecha final no puede ser anterior a la inicial.'})

        return Response(reporte_compromisos(
            timezone.localdate(), afianzadora_id, estado, tipo, categoria, aceptacion, desde, hasta,
        ))