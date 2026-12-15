# saga/comisiones.py
"""
Reporte de comisiones.

Cada importe se calcula POR TRÁMITE (redondeado a centavos) y el resumen por ramo y movimiento es la
suma de esos importes, así el detalle y el resumen siempre cuadran.

Por cada trámite cuya fecha `CAMPO_PERIODO` (hoy `fecha_pago`; los que no la tienen no entran) cae en el periodo y cuyo (afianzadora, ramo, movimiento) está parametrizado:
  comisión          = prima total × % de comisión del movimiento
  gasto expedición  = gasto de expedición de la afianzadora × su % de comisión (catálogo),
                      solo si el movimiento tiene activado "aplica gasto de expedición"
  comisión pronto pago = prima total × % de pronto pago, si pagó a tiempo
  comisión total    = comisión + gasto de expedición + comisión pronto pago

Programa de proveedores (agente `AGENTE_PROGRAMA_PROVEEDORES`, hoy RBG-PP): si el movimiento tiene un
"descuento programa de proveedores", a la comisión ya calculada se le resta ese %
(2,600 × 35% = 910; − 70% = 273). El descuento afecta solo a la comisión, no al gasto de expedición ni al pronto pago.
Si el movimiento no tiene ese descuento, esos trámites NO entran al reporte (como antes).

Pronto pago: aplica cuando el movimiento lo tiene activo, el trámite tiene fecha_pago y fecha_termino, y
(fecha_pago - fecha_termino) <= DIAS_PRONTO_PAGO días (un pago anterior a la fecha de término también cuenta).
"""
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db.models import Count, Q, Sum

from .metas_views import ESTATUS_EXCLUIDOS, agentes_excluidos, tramites_para_ventas
from .models import ComisionMovimiento, GastoExpedicion, Tramite

# Fecha con la que se decide a qué periodo pertenece un trámite: 'fecha_pago' o 'fecha_termino'.
CAMPO_PERIODO = 'fecha_pago'
DIAS_PRONTO_PAGO = 10
# Agente (Tramite.agente_nombre) que identifica los trámites del programa de proveedores.
# Se puede cambiar en settings.py:  SAGA_AGENTE_PROVEEDORES = 'RBG-PP'
AGENTE_PROGRAMA_PROVEEDORES = 'RBG-PP'
CENTAVO = Decimal('0.01')
CERO = Decimal('0.00')


def _q2(valor):
    return Decimal(valor).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def _agente_proveedores():
    return str(getattr(settings, 'SAGA_AGENTE_PROVEEDORES', AGENTE_PROGRAMA_PROVEEDORES)).strip().lower()


def _tramites_con_proveedores(movimientos):
    """
    Igual que `tramites_para_ventas`, pero SIN quitar a los agentes ignorados ni los trámites marcados como
    programa de proveedores: el reporte decide uno por uno (según el descuento parametrizado del movimiento).
    """
    return Tramite.objects.filter(movimiento_id__in=movimientos).exclude(estatus_id__in=ESTATUS_EXCLUIDOS)


def _totales(filas):
    suma = lambda campo: _q2(sum((f[campo] for f in filas), CERO))
    return {
        'tramites': sum(f['tramites'] for f in filas),
        'prima_total': suma('prima_total'),
        'comision': suma('comision'),
        'gasto_expedicion': suma('gasto_expedicion'),
        'descuento_proveedores': suma('descuento_proveedores'),
        'comision_pronto_pago': suma('comision_pronto_pago'),
        'comision_total': suma('comision_total'),
    }


def _vacio(desde, hasta, afianzadora_id, detalle):
    reporte = {
        'desde': desde.isoformat(), 'hasta': hasta.isoformat(), 'afianzadora_id': afianzadora_id,
        'filas': [], 'totales': _totales([]), 'afianzadoras_sin_gasto': [],
        'no_considerados': {'tramites': 0, 'prima_total': 0.0},
        'dias_pronto_pago': DIAS_PRONTO_PAGO,
    }
    if detalle:
        reporte['detalle'] = []
    return reporte


def reporte_comisiones(desde, hasta, afianzadora_id=None, detalle=False):
    configs = ComisionMovimiento.objects.select_related('comision_ramo__ramo', 'movimiento')
    if afianzadora_id:
        configs = configs.filter(comision_ramo__afianzadora_id=afianzadora_id)
    configs = list(configs)
    if not configs:
        return _vacio(desde, hasta, afianzadora_id, detalle)

    gastos = {g.afianzadora_id: g for g in GastoExpedicion.objects.all()}
    combos = {
        (c.comision_ramo.afianzadora_id, c.comision_ramo.ramo_id, c.movimiento_id): c for c in configs
    }

    # Trámites del periodo con las mismas reglas de venta (sin anulaciones, agentes ignorados, etc.),
    # pero con los movimientos que se parametrizaron.
    base = _tramites_con_proveedores(sorted({c.movimiento_id for c in configs})).filter(
        afianzadora_id__in={k[0] for k in combos},
        tipo_fianza__ramo_id__in={k[1] for k in combos},
        **{f'{CAMPO_PERIODO}__gte': desde, f'{CAMPO_PERIODO}__lte': hasta},
    )
    tramites = base.order_by(CAMPO_PERIODO, 'folio').values(
        'folio', 'numero_fianza', 'agente_nombre', 'programa_proveedores', 'fecha_termino', 'fecha_pago', 'cliente_nombre', 'afianzadora_id',
        'tipo_fianza__ramo_id', 'tipo_fianza__nombre', 'movimiento_id', 'prima_total',
    )

    proveedores = _agente_proveedores()
    ignorados = {a.lower() for a in agentes_excluidos()}

    grupos = {}
    filas_detalle = []
    for t in tramites:
        clave = (t['afianzadora_id'], t['tipo_fianza__ramo_id'], t['movimiento_id'])
        cfg = combos.get(clave)
        if cfg is None:   # el ramo y el movimiento existen, pero no juntos para esa afianzadora
            continue

        agente = (t['agente_nombre'] or '').strip().lower()
        es_proveedores = bool(proveedores) and agente == proveedores
        if es_proveedores:
            if cfg.descuento_programa_proveedores is None:   # sin descuento parametrizado: no entra
                continue
        elif t['programa_proveedores'] or agente in ignorados:   # mismas reglas de venta de siempre
            continue

        prima = _q2(t['prima_total'] or CERO)
        gasto = gastos.get(clave[0])
        comision_base = _q2(prima * cfg.porcentaje_comision / 100)
        descuento = (
            _q2(comision_base * cfg.descuento_programa_proveedores / 100) if es_proveedores else CERO
        )
        comision = comision_base - descuento
        gasto_exp = (
            _q2(gasto.monto * gasto.porcentaje_comision / 100)
            if cfg.aplica_gasto_expedicion and gasto else CERO
        )
        a_tiempo = bool(
            cfg.pronto_pago and t['fecha_pago'] and t['fecha_termino']
            and (t['fecha_pago'] - t['fecha_termino']).days <= DIAS_PRONTO_PAGO
        )
        pronto = _q2(prima * cfg.porcentaje_pronto_pago / 100) if a_tiempo else CERO
        total = comision + gasto_exp + pronto

        g = grupos.setdefault(clave, {
            'tramites': 0, 'prima_total': CERO, 'comision': CERO, 'gasto_expedicion': CERO,
            'tramites_proveedores': 0, 'descuento_proveedores': CERO,
            'tramites_pronto_pago': 0, 'comision_pronto_pago': CERO, 'comision_total': CERO,
        })
        g['tramites'] += 1
        g['prima_total'] += prima
        g['comision'] += comision
        g['tramites_proveedores'] += 1 if es_proveedores else 0
        g['descuento_proveedores'] += descuento
        g['gasto_expedicion'] += gasto_exp
        g['comision_pronto_pago'] += pronto
        g['comision_total'] += total
        g['tramites_pronto_pago'] += 1 if a_tiempo else 0

        if detalle:
            filas_detalle.append({
                'folio': t['folio'] or 'S/F',
                'numero_fianza': t['numero_fianza'] or '',
                'fecha_termino': t['fecha_termino'].isoformat() if t['fecha_termino'] else '',
                'fecha_pago': t['fecha_pago'].isoformat() if t['fecha_pago'] else '',
                'cliente_nombre': t['cliente_nombre'] or '',
                'afianzadora_id': clave[0],
                'afianzadora_nombre': cfg.comision_ramo.afianzadora_nombre,
                'ramo_nombre': cfg.comision_ramo.ramo.nombre,
                'tipo_fianza_nombre': t['tipo_fianza__nombre'] or '',
                'movimiento_nombre': cfg.movimiento.nombre,
                'prima_total': prima,
                'porcentaje_comision': cfg.porcentaje_comision,
                'comision': comision,
                'programa_proveedores': es_proveedores,
                'porcentaje_descuento_proveedores': cfg.descuento_programa_proveedores if es_proveedores else None,
                'descuento_proveedores': descuento,
                'aplica_gasto_expedicion': cfg.aplica_gasto_expedicion,
                'gasto_expedicion': gasto_exp,
                'pronto_pago': a_tiempo,
                'porcentaje_pronto_pago': cfg.porcentaje_pronto_pago,
                'comision_pronto_pago': pronto,
                'comision_total': total,
            })

    filas = []
    for clave, g in grupos.items():
        cfg = combos[clave]
        filas.append({
            'afianzadora_id': clave[0],
            'afianzadora_nombre': cfg.comision_ramo.afianzadora_nombre,
            'ramo_id': clave[1],
            'ramo_nombre': cfg.comision_ramo.ramo.nombre,
            'movimiento_id': clave[2],
            'movimiento_nombre': cfg.movimiento.nombre,
            'porcentaje_comision': cfg.porcentaje_comision,
            'descuento_programa_proveedores': cfg.descuento_programa_proveedores,
            'aplica_gasto_expedicion': cfg.aplica_gasto_expedicion,
            # falta el gasto en el catálogo SOLO si este movimiento debería cobrarlo
            'gasto_sin_configurar': cfg.aplica_gasto_expedicion and clave[0] not in gastos,
            'pronto_pago_activo': cfg.pronto_pago,
            'porcentaje_pronto_pago': cfg.porcentaje_pronto_pago,
            **g,
        })
    filas.sort(key=lambda f: (f['afianzadora_nombre'], f['ramo_nombre'], f['movimiento_nombre']))

    # Ventas del periodo que quedaron fuera del reporte por falta de parametrización
    ventas = tramites_para_ventas().filter(**{f'{CAMPO_PERIODO}__gte': desde, f'{CAMPO_PERIODO}__lte': hasta})
    if afianzadora_id:
        ventas = ventas.filter(afianzadora_id=afianzadora_id)
    cubiertas = Q()
    for afi, ramo, mov in combos:
        cubiertas |= Q(afianzadora_id=afi, tipo_fianza__ramo_id=ramo, movimiento_id=mov)
    fuera = ventas.exclude(cubiertas).aggregate(n=Count('id'), prima=Sum('prima_total'))

    sin_gasto = {f['afianzadora_id']: f['afianzadora_nombre'] for f in filas if f['gasto_sin_configurar']}

    reporte = {
        'desde': desde.isoformat(),
        'hasta': hasta.isoformat(),
        'afianzadora_id': afianzadora_id,
        'filas': filas,
        'totales': _totales(filas),
        'afianzadoras_sin_gasto': [{'id': k, 'nombre': v} for k, v in sorted(sin_gasto.items())],
        'no_considerados': {'tramites': fuera['n'], 'prima_total': float(_q2(fuera['prima'] or CERO))},
        'dias_pronto_pago': DIAS_PRONTO_PAGO,
    }
    if detalle:
        filas_detalle.sort(key=lambda d: (d['afianzadora_nombre'], d[CAMPO_PERIODO], d['folio']))
        reporte['detalle'] = filas_detalle
    return reporte


def a_json(reporte):
    """Los importes salen como números (no como Decimal) para el frontend."""
    def numero(v):
        return float(v) if isinstance(v, Decimal) else v
    resultado = {
        **reporte,
        'filas': [{k: numero(v) for k, v in fila.items()} for fila in reporte['filas']],
        'totales': {k: numero(v) for k, v in reporte['totales'].items()},
    }
    if 'detalle' in reporte:
        resultado['detalle'] = [{k: numero(v) for k, v in d.items()} for d in reporte['detalle']]
    return resultado