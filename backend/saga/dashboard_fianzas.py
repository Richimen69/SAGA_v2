# saga/dashboard_fianzas.py
import calendar
import logging
from datetime import date, timedelta

from django.conf import settings
from django.db.models import Count, F, Max, Min, Q, Sum
from django.db.models.functions import ExtractMonth, TruncMonth
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .legacy_helpers import get_afianzadoras
from .metas_views import MOVIMIENTOS_ANULACION, _parse_anio, calcular_avance, excluir_agentes, tramites_para_ventas
from .models import Compromiso, MetaConversion, Tramite

logger = logging.getLogger(__name__)

# Estatus de pago que cuentan en la COBRANZA pendiente. PENDIENTE no cuenta.
ESTATUS_PAGO_COBRANZA = ['NO PAGADA', 'SE MANDÓ RECIBO']

# Compromisos de pago = trámites en este estatus (su id) con este estatus de pago.
# El id se puede cambiar en settings.py con SAGA_ESTATUS_COMPROMISO_PAGO (por si otra base de datos usa otro id).
ESTATUS_COMPROMISO_PAGO = 18
ESTATUS_PAGO_COMPROMISO = 'NO PAGADA'

# (clave, etiqueta, desde, hasta) en días desde la fecha del trámite; None = sin límite
TRAMOS_ANTIGUEDAD = [
    ('0-30', '0–30 días', None, 30),
    ('31-90', '31–90 días', 31, 90),
    ('91-180', '91–180 días', 91, 180),
    ('mas-180', '> 180 días', 181, None),
]

# Tope de trámites que devuelve el detalle de un tramo (se muestran los de mayor monto)
MAX_DETALLE_COBRANZA = 1000

MAX_COMPROMISOS_LISTADOS = 200  # tope de trámites que devuelve el listado de compromisos
MAX_DIAS_PERIODO = 3660  # ~10 años: tope razonable para un rango personalizado
MESES_ES = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']


def _f(valor, decimales=2):
    return round(float(valor or 0), decimales)


def _filtrar(qs, afianzadora_id):
    return qs.filter(afianzadora_id=afianzadora_id) if afianzadora_id else qs


def _mismo_dia_anio_anterior(fecha):
    try:
        return fecha.replace(year=fecha.year - 1)
    except ValueError:  # 29 de febrero
        return fecha.replace(year=fecha.year - 1, day=28)


# ───────────────────────── ventas ─────────────────────────
def _ventas(anio, afianzadora_id, hoy):
    actual = _filtrar(tramites_para_ventas(anio), afianzadora_id)
    totales = actual.aggregate(
        prima=Sum('prima_total'),
        tramites=Count('id'),
        con_prima=Count('id', filter=Q(prima_total__gt=0)),
    )

    # Mismo periodo del año anterior: del 1 de enero hasta el mismo día del corte
    # (si se consulta un año pasado, el año anterior completo).
    corte_anio = min(hoy, date(anio, 12, 31))
    anterior = None
    if corte_anio >= date(anio, 1, 1):
        limite = _mismo_dia_anio_anterior(corte_anio)
        prima_anterior = (
            _filtrar(tramites_para_ventas(anio - 1), afianzadora_id)
            .filter(fecha_termino__lte=limite)
            .aggregate(prima=Sum('prima_total'))['prima']
        )
        prima_anterior = _f(prima_anterior)
        prima_actual = _f(totales['prima'])
        anterior = {
            'total_prima': prima_anterior,
            'variacion_pct': round((prima_actual - prima_anterior) / prima_anterior * 100, 1)
            if prima_anterior > 0 else None,
        }

    def por_mes(anio_consulta):
        filas = (
            _filtrar(tramites_para_ventas(anio_consulta), afianzadora_id)
            .annotate(mes=ExtractMonth('fecha_termino'))
            .values('mes')
            .annotate(total=Sum('prima_total'))
            .order_by()
        )
        return {f['mes']: _f(f['total']) for f in filas}

    meses_actual, meses_anterior = por_mes(anio), por_mes(anio - 1)

    if anterior is not None:
        anterior['total_anio_completo'] = _f(sum(meses_anterior.values()))

    # Con qué se compara cada mes del año anterior:
    #  - meses ya cerrados: el mes completo;
    #  - el mes del corte (el que está en curso): solo hasta el mismo día, o se compararía contra un mes entero;
    #  - meses que aún no transcurren: nada.
    comparable = {}
    for m in range(1, 13):
        if corte_anio < date(anio, 1, 1) or m > corte_anio.month:
            comparable[m] = None
        elif m < corte_anio.month:
            comparable[m] = meses_anterior.get(m, 0.0)
        else:
            parcial = (
                _filtrar(tramites_para_ventas(anio - 1), afianzadora_id)
                .filter(
                    fecha_termino__gte=date(anio - 1, m, 1),
                    fecha_termino__lte=_mismo_dia_anio_anterior(corte_anio),
                )
                .aggregate(prima=Sum('prima_total'))['prima']
            )
            comparable[m] = _f(parcial)

    def variacion(mes):
        base = comparable[mes]
        if base is None or base <= 0:
            return None  # sin base de comparación (el mes no ha llegado, o el año anterior no vendió)
        return round((meses_actual.get(mes, 0.0) - base) / base * 100, 1)

    return {
        'total_prima': _f(totales['prima']),
        'total_tramites': totales['tramites'],
        'tramites_con_prima': totales['con_prima'],
        'anio_anterior': anterior,
        'mensual': [
            {
                'mes': m,
                'actual': meses_actual.get(m, 0.0),
                'anterior': meses_anterior.get(m, 0.0),
                'anterior_comparable': comparable[m],
                'variacion_pct': variacion(m),
            }
            for m in range(1, 13)
        ],
    }


# ───────────────────────── convención ─────────────────────────
def _avance_conversion(anio, afianzadora_id):
    metas = MetaConversion.objects.filter(anio=anio).prefetch_related('tipos__tipo_fianza__ramo', 'meses')
    if afianzadora_id:
        metas = metas.filter(afianzadora_id=afianzadora_id)
    return calcular_avance(list(metas), anio)


def _metricas_meta(meta, avance, prima_sin_ramo, anio, hoy, ajuste_meses=0.0, meses=()):
    """Avance, faltante, ritmo y proyección de UNA meta anual."""
    faltante = max(meta - avance, 0.0)

    dias_anio = 366 if calendar.isleap(anio) else 365
    if anio < hoy.year:
        transcurridos = dias_anio
    elif anio > hoy.year:
        transcurridos = 0
    else:
        transcurridos = hoy.timetuple().tm_yday
    restantes = dias_anio - transcurridos
    meses_transcurridos = transcurridos / dias_anio * 12
    meses_restantes = restantes / dias_anio * 12

    if faltante == 0:
        ritmo_requerido = 0.0
    elif meses_restantes > 0:
        ritmo_requerido = faltante / meses_restantes
    else:
        ritmo_requerido = None  # el año ya terminó y no se alcanzó

    proyeccion = avance / transcurridos * dias_anio if transcurridos else None

    return {
        'meta': _f(meta),
        'avance': _f(avance),
        'porcentaje': round(avance / meta * 100, 1),
        'faltante': _f(faltante),
        'prima_sin_ramo': _f(prima_sin_ramo),
        # Meses que cuentan multiplicados (p. ej. ×2) y lo que aportan al avance: ya están incluidos en `avance`
        'meses_multiplicados': list(meses),
        'ajuste_meses': _f(ajuste_meses),
        'dias_restantes': restantes,
        'ritmo_actual_mensual': _f(avance / meses_transcurridos) if meses_transcurridos else None,
        'ritmo_requerido_mensual': _f(ritmo_requerido) if ritmo_requerido is not None else None,
        'proyeccion_cierre': _f(proyeccion) if proyeccion is not None else None,
        'proyeccion_pct': round(proyeccion / meta * 100, 1) if proyeccion is not None else None,
    }


def _convencion(resultados, anio, hoy, consolidado):
    """
    La meta de conversión es individual de cada afianzadora, así que NUNCA se suman.
      - Con una afianzadora elegida: el detalle de su meta.
      - Sin afianzadora (consolidado): una entrada por afianzadora en `por_afianzadora`,
        cada una medida contra su propia meta.
    """
    if not resultados:
        return {'configurada': False, 'afianzadoras_configuradas': 0}

    if consolidado:
        por_afianzadora = sorted(
            (
                {
                    'afianzadora_id': r['afianzadora_id'],
                    'afianzadora_nombre': r['afianzadora_nombre'],
                    **_metricas_meta(
                        r['meta_conversion'], r['total_aceptado'], r['prima_sin_ramo'], anio, hoy,
                        r['ajuste_meses'], r['meses'],
                    ),
                }
                for r in resultados
            ),
            key=lambda p: p['afianzadora_nombre'],
        )
        return {
            'configurada': True,
            'afianzadoras_configuradas': len(por_afianzadora),
            'por_afianzadora': por_afianzadora,
        }

    r = resultados[0]
    return {
        'configurada': True,
        'afianzadoras_configuradas': 1,
        **_metricas_meta(r['meta_conversion'], r['total_aceptado'], r['prima_sin_ramo'], anio, hoy, r['ajuste_meses'], r['meses']),
    }


# ───────────────────────── ventas del periodo (rango de fechas) ─────────────────────────
def _fraccion_de_anios(desde, hasta):
    """Cuánto del año (o años) abarca el rango: 1.0 = un año completo."""
    total = 0.0
    for anio in range(desde.year, hasta.year + 1):
        inicio, fin = max(desde, date(anio, 1, 1)), min(hasta, date(anio, 12, 31))
        total += ((fin - inicio).days + 1) / (366 if calendar.isleap(anio) else 365)
    return total


def _meses_del_periodo(desde, hasta):
    anio, mes = desde.year, desde.month
    while (anio, mes) <= (hasta.year, hasta.month):
        yield anio, mes
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)


def _clave(afianzadora_id):
    return str(afianzadora_id) if afianzadora_id is not None else 'sin'


def _periodo(desde, hasta, personalizado, afianzadora_id, resultados):
    """
    Lo que antes alimentaba la gráfica general: prima total del rango, venta mensual
    por afianzadora y resumen por afianzadora (meta general prorrateada al rango).
    Con rango personalizado o sin él, es el mismo cálculo y el mismo filtro que el Excel.
    """
    base = _filtrar(tramites_para_ventas(), afianzadora_id).filter(
        fecha_termino__gte=desde, fecha_termino__lte=hasta
    )
    totales = base.aggregate(prima=Sum('prima_total'), tramites=Count('id'))

    por_afianzadora = {
        v['afianzadora_id']: v
        for v in base.values('afianzadora_id')
        .annotate(venta=Sum('prima_total'), tramites=Count('id'), nombre=Max('afianzadora_nombre'))
        .order_by()
    }
    por_mes = {
        (f['afianzadora_id'], f['mes'].year, f['mes'].month): _f(f['venta'])
        for f in base.annotate(mes=TruncMonth('fecha_termino'))
        .values('afianzadora_id', 'mes')
        .annotate(venta=Sum('prima_total'))
        .order_by()
    }

    # La meta general vive en la BD legacy. Si no responde, el resto del dashboard sigue.
    try:
        metas_generales = {a['id']: _f(a['meta_general']) for a in get_afianzadoras()}
    except Exception:
        logger.warning('No se pudo leer la meta general de la BD legacy', exc_info=True)
        metas_generales = {}

    conversion = {r['afianzadora_id']: r for r in resultados}
    fraccion = _fraccion_de_anios(desde, hasta)

    # Una afianzadora con meta de conversión pero sin ventas también aparece (con 0)
    filas_base = {
        afi_id: (v['nombre'], _f(v['venta']), v['tramites']) for afi_id, v in por_afianzadora.items()
    }
    for afi_id, r in conversion.items():
        filas_base.setdefault(afi_id, (r['afianzadora_nombre'], 0.0, 0))

    resumen = []
    for afi_id, (nombre, venta, tramites) in filas_base.items():
        meta_general = metas_generales.get(afi_id) or None
        meta_periodo = round(meta_general * fraccion, 2) if meta_general else None
        conv = conversion.get(afi_id)
        resumen.append({
            'afianzadora_id': afi_id,
            'nombre': nombre or 'Sin afianzadora',
            'tramites': tramites,
            'venta': venta,
            'meta_general': meta_general,
            'meta_general_periodo': meta_periodo,
            'avance_meta_general_pct': round(venta / meta_periodo * 100, 1) if meta_periodo else None,
            'meta_conversion': conv['meta_conversion'] if conv else None,
            'conversion_aceptado': conv['total_aceptado'] if conv else None,
            'conversion_pct': conv['porcentaje_cumplimiento'] if conv else None,
        })
    resumen.sort(key=lambda f: (-f['venta'], f['nombre']))

    # Series de la gráfica: solo afianzadoras con ventas en el rango, de mayor a menor
    con_ventas = [f for f in resumen if f['tramites'] > 0]
    mismo_anio = desde.year == hasta.year
    meses = []
    for anio, mes in _meses_del_periodo(desde, hasta):
        etiqueta = MESES_ES[mes - 1] if mismo_anio else f'{MESES_ES[mes - 1]} {anio}'
        meses.append({
            'mes': f'{anio}-{mes:02d}',
            'etiqueta': etiqueta,
            'valores': {_clave(f['afianzadora_id']): por_mes.get((f['afianzadora_id'], anio, mes), 0.0)
                        for f in con_ventas},
        })

    return {
        'desde': desde.isoformat(),
        'hasta': hasta.isoformat(),
        'personalizado': personalizado,
        'total_prima': _f(totales['prima']),
        'total_tramites': totales['tramites'],
        'serie_mensual': {
            'afianzadoras': [{'clave': _clave(f['afianzadora_id']), 'nombre': f['nombre']} for f in con_ventas],
            'meses': meses,
        },
        'resumen_afianzadoras': resumen,
    }


# ───────────────────────── cobranza ─────────────────────────
def _base_cobranza(afianzadora_id):
    # Foto de hoy: sin filtro de año. Las reglas de "venta" siguen aplicando.
    return _filtrar(tramites_para_ventas(), afianzadora_id).filter(estatus_pago__in=ESTATUS_PAGO_COBRANZA)


def _en_tramo(qs, desde, hasta, hoy):
    """Trámites cuya antigüedad (días desde la fecha del trámite) cae en el tramo. Lo usan el resumen y el detalle."""
    if desde is not None:
        qs = qs.filter(fecha__lte=hoy - timedelta(days=desde))
    if hasta is not None:
        qs = qs.filter(fecha__gte=hoy - timedelta(days=hasta))
    return qs


def _cobranza(afianzadora_id, hoy):
    base = _base_cobranza(afianzadora_id)
    totales = base.aggregate(
        monto=Sum('prima_total'),
        tramites=Count('id'),
        con_prima=Count('id', filter=Q(prima_total__gt=0)),
    )
    no_pagada = base.filter(estatus_pago='NO PAGADA').aggregate(
        monto=Sum('prima_total'), tramites=Count('id')
    )

    antiguedad = []
    for clave, etiqueta, desde, hasta in TRAMOS_ANTIGUEDAD:
        agregado = _en_tramo(base, desde, hasta, hoy).aggregate(monto=Sum('prima_total'), tramites=Count('id'))
        antiguedad.append({
            'clave': clave,
            'etiqueta': etiqueta,
            'monto': _f(agregado['monto']),
            'tramites': agregado['tramites'],
        })

    top_clientes = (
        base.values('cliente_id', 'cliente_nombre')
        .annotate(saldo=Sum('prima_total'), tramites=Count('id'))
        .filter(saldo__gt=0)
        .order_by('-saldo')[:5]
    )

    return {
        'monto_total': _f(totales['monto']),
        'total_tramites': totales['tramites'],
        'tramites_con_prima': totales['con_prima'],
        'no_pagada': {'monto': _f(no_pagada['monto']), 'tramites': no_pagada['tramites']},
        'antiguedad': antiguedad,
        'top_clientes': [
            {
                'cliente_id': c['cliente_id'],
                'cliente_nombre': c['cliente_nombre'] or 'Sin cliente',
                'saldo': _f(c['saldo']),
                'tramites': c['tramites'],
            }
            for c in top_clientes
        ],
    }


def detalle_cobranza(clave_tramo, afianzadora_id, hoy):
    """
    Los trámites de un tramo de antigüedad de la cobranza, uno por uno (mayor monto primero).
    Usa la misma base y el mismo tramo que el resumen, así que su suma coincide con la barra.
    """
    tramo = next((t for t in TRAMOS_ANTIGUEDAD if t[0] == clave_tramo), None)
    if tramo is None:
        raise ValueError(clave_tramo)
    _, etiqueta, desde, hasta = tramo

    qs = _en_tramo(_base_cobranza(afianzadora_id), desde, hasta, hoy)
    totales = qs.aggregate(n=Count('id'), monto=Sum('prima_total'))
    filas = (
        qs.order_by(F('prima_total').desc(nulls_last=True), 'fecha', 'folio')   # PostgreSQL pone los NULL primero en DESC
        .values('folio', 'cliente_nombre', 'afianzadora_nombre', 'movimiento__nombre', 'fecha', 'estatus_pago', 'prima_total')
        [:MAX_DETALLE_COBRANZA]
    )

    return {
        'tramo': {'clave': clave_tramo, 'etiqueta': etiqueta},
        'corte': hoy.isoformat(),
        'afianzadora_id': afianzadora_id,
        'total_tramites': totales['n'],
        'monto_total': _f(totales['monto']),
        'limite': MAX_DETALLE_COBRANZA,
        'truncado': totales['n'] > MAX_DETALLE_COBRANZA,
        'tramites': [
            {
                'folio': t['folio'] or 'S/F',
                'cliente_nombre': t['cliente_nombre'] or 'Sin cliente',
                'afianzadora_nombre': t['afianzadora_nombre'] or '',
                'movimiento_nombre': t['movimiento__nombre'] or '',
                'fecha': t['fecha'].isoformat() if t['fecha'] else '',
                'dias': (hoy - t['fecha']).days if t['fecha'] else None,
                'estatus_pago': t['estatus_pago'] or '',
                'prima_total': _f(t['prima_total']),
            }
            for t in filas
        ],
    }


# ───────────────────────── compromisos ─────────────────────────
def tramites_compromiso_pago(afianzadora_id=None):
    """
    Compromisos de pago = trámites en el estatus de compromiso (id 18) y con estatus de pago NO PAGADA.
    Es una foto de hoy (sin filtro de año). Con las mismas exclusiones del resto del dashboard:
    agentes ignorados y anulaciones. Con afianzadora elegida, solo los suyos.

    FUENTE ÚNICA: la usan la tarjeta del dashboard y el reporte de compromisos, para que siempre cuadren.
    """
    estatus = getattr(settings, 'SAGA_ESTATUS_COMPROMISO_PAGO', ESTATUS_COMPROMISO_PAGO)
    return _filtrar(
        excluir_agentes(
            Tramite.objects.filter(estatus_id=estatus, estatus_pago=ESTATUS_PAGO_COMPROMISO)
        ).exclude(movimiento_id__in=MOVIMIENTOS_ANULACION),
        afianzadora_id,
    )


def _compromisos(afianzadora_id, hoy):
    """Bloque de la tarjeta "Compromisos de pago" del dashboard (ver tramites_compromiso_pago)."""
    base = tramites_compromiso_pago(afianzadora_id)
    totales = base.aggregate(n=Count('id'), monto=Sum('prima_total'))

    # Fecha de vencimiento (opcional): la del compromiso abierto más próximo del trámite, si tiene registrado uno
    vencimientos = dict(
        Compromiso.objects.filter(tramite__in=base, completado=False)
        .values('tramite_id')
        .annotate(vence=Min('fecha_vencimiento'))
        .values_list('tramite_id', 'vence')
    )

    tramites = list(base.values('id', 'folio', 'cliente_nombre', 'afianzadora_nombre', 'prima_total', 'observaciones_pago'))
    # Primero los que tienen vencimiento (el más próximo arriba), después el resto de mayor a menor monto
    tramites.sort(key=lambda t: (
        vencimientos.get(t['id']) is None,
        vencimientos.get(t['id']) or date.max,
        -(t['prima_total'] or 0),
        t['folio'] or '',
    ))

    items = []
    for t in tramites[:MAX_COMPROMISOS_LISTADOS]:
        vence = vencimientos.get(t['id'])
        items.append({
            'id': t['id'],
            'folio': t['folio'] or 'S/F',
            'cliente_nombre': t['cliente_nombre'] or 'Sin cliente',
            'afianzadora_nombre': t['afianzadora_nombre'] or '',
            'monto': _f(t['prima_total']),
            'observaciones_pago': t['observaciones_pago'] or '',
            'fecha_vencimiento': vence.isoformat() if vence else None,
            'dias_para_vencer': (vence - hoy).days if vence else None,
            'vencido': bool(vence and vence < hoy),
        })

    return {
        'abiertos': totales['n'],
        'monto_abierto': _f(totales['monto']),
        'proximos_vencimientos': [v.isoformat() for v in sorted(set(vencimientos.values()))[:2]],
        'listado_abiertos': items,
        'limite_listado': MAX_COMPROMISOS_LISTADOS,
        'truncado': totales['n'] > MAX_COMPROMISOS_LISTADOS,
    }


def construir_dashboard(anio, afianzadora_id, hoy, desde=None, hasta=None):
    """
    Los bloques anuales (KPIs, alcance, comparativo, cobranza, compromisos) dependen de `anio`.
    El bloque `periodo` (gráfica general, total, resumen y Excel) depende del rango
    [desde, hasta]; sin rango es el año completo.
    """
    personalizado = desde is not None and hasta is not None
    if not personalizado:
        desde, hasta = date(anio, 1, 1), date(anio, 12, 31)

    resultados = _avance_conversion(anio, afianzadora_id)  # se calcula una sola vez
    return {
        'anio': anio,
        'corte': hoy.isoformat(),
        'afianzadora_id': afianzadora_id,
        'tramites_analizados': _filtrar(tramites_para_ventas(), afianzadora_id).count(),
        'ventas': _ventas(anio, afianzadora_id, hoy),
        'convencion': _convencion(resultados, anio, hoy, consolidado=afianzadora_id is None),
        'periodo': _periodo(desde, hasta, personalizado, afianzadora_id, resultados),
        'cobranza': _cobranza(afianzadora_id, hoy),
        'compromisos': _compromisos(afianzadora_id, hoy),
    }


def _parse_fecha(raw, nombre):
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ValidationError({nombre: 'Usa el formato AAAA-MM-DD.'})


class DashboardFianzasView(APIView):
    """
    GET /api/dashboard-fianzas/?anio=2026&afianzadora_id=1&fecha_inicio=2026-03-01&fecha_fin=2026-06-30
    Sin afianzadora_id devuelve el consolidado de todas. Sin fechas, `periodo` es el año completo.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        anio = _parse_anio(request)

        afianzadora_id = None
        raw = request.query_params.get('afianzadora_id')
        if raw:
            try:
                afianzadora_id = int(raw)
            except ValueError:
                raise ValidationError({'afianzadora_id': 'Debe ser un número entero.'})

        raw_inicio = request.query_params.get('fecha_inicio')
        raw_fin = request.query_params.get('fecha_fin')
        desde = hasta = None
        if raw_inicio or raw_fin:
            if not (raw_inicio and raw_fin):
                raise ValidationError({'fecha_inicio': 'Indica fecha_inicio y fecha_fin juntas.'})
            desde = _parse_fecha(raw_inicio, 'fecha_inicio')
            hasta = _parse_fecha(raw_fin, 'fecha_fin')
            if desde > hasta:
                raise ValidationError({'fecha_fin': 'La fecha final no puede ser anterior a la inicial.'})
            if (hasta - desde).days > MAX_DIAS_PERIODO:
                raise ValidationError({'fecha_fin': 'El rango no puede superar 10 años.'})

        return Response(construir_dashboard(anio, afianzadora_id, timezone.localdate(), desde, hasta))


class DetalleCobranzaView(APIView):
    """
    GET /api/dashboard-fianzas/cobranza/?tramo=31-90&afianzadora_id=1
    Los trámites de un tramo de antigüedad de la cobranza (tramo: 0-30, 31-90, 91-180 o mas-180).
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        claves = [t[0] for t in TRAMOS_ANTIGUEDAD]
        tramo = request.query_params.get('tramo')
        if tramo not in claves:
            raise ValidationError({'tramo': f'Debe ser uno de: {", ".join(claves)}.'})

        afianzadora_id = None
        raw = request.query_params.get('afianzadora_id')
        if raw:
            try:
                afianzadora_id = int(raw)
            except ValueError:
                raise ValidationError({'afianzadora_id': 'Debe ser un número entero.'})

        return Response(detalle_cobranza(tramo, afianzadora_id, timezone.localdate()))