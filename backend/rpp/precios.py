# rpp/precios.py
from decimal import ROUND_HALF_UP, Decimal

from .models import CostoMunicipioRPP, ParametrosFiscalesRPP

CENT = Decimal('0.01')


def _r(x):
    """ROUND(x, 2) de Excel (mitades hacia arriba)."""
    return Decimal(x).quantize(CENT, rounding=ROUND_HALF_UP)


def tasas_actuales():
    """(IVA, ret. ISR, ret. IVA) vigentes, de ParametrosFiscalesRPP."""
    par = ParametrosFiscalesRPP.actual()
    return par.tasa_iva, par.retencion_isr, par.retencion_iva


def desglose_fiscal(subtotal, tasas=None):
    """
    Misma fórmula que el Excel «Cálculo de recibo de honorarios». El precio que se captura es el
    SUBTOTAL (bruto). `tasas` = (IVA, ret. ISR sobre subtotal, fracción del IVA que se retiene); si no
    se dan, se usan las vigentes (catálogo «Parámetros fiscales»).
    """
    tasa_iva, ret_isr, ret_iva = (Decimal(str(x)) for x in (tasas or tasas_actuales()))
    subtotal = Decimal(subtotal)
    iva = _r(subtotal * tasa_iva)
    total_factura = subtotal + iva
    r_isr = _r(subtotal * ret_isr)
    r_iva = _r(iva * ret_iva)
    return {
        'subtotal': _r(subtotal),
        'iva': iva,
        'total_factura': _r(total_factura),
        'retencion_isr': r_isr,
        'retencion_iva': r_iva,
        'total_retenciones': r_isr + r_iva,
        'neto': _r(total_factura - (r_isr + r_iva)),
    }


def calcular_precio(tipo_tramite, tiempo_entrega, municipio=None):
    """Costo del trámite (el del municipio si existe; si no, el base) + recargo del tiempo de entrega.
    `total` es el precio BRUTO (subtotal); además trae el desglose fiscal y el neto."""
    costo = tipo_tramite.costo_base
    por_municipio = False
    if municipio is not None:
        especifico = CostoMunicipioRPP.objects.filter(tipo_tramite=tipo_tramite, municipio=municipio).first()
        if especifico:
            costo, por_municipio = especifico.costo, True
    recargo = tiempo_entrega.recargo if tiempo_entrega else Decimal('0')
    tasas = tasas_actuales()
    f = desglose_fiscal(costo + recargo, tasas)
    return {
        'costo_tramite': costo,
        'recargo_entrega': recargo,
        'total': costo + recargo,
        'costo_por_municipio': por_municipio,
        'iva': f['iva'],
        'total_factura': f['total_factura'],
        'retencion_isr': f['retencion_isr'],
        'retencion_iva': f['retencion_iva'],
        'neto': f['neto'],
        'tasa_iva': tasas[0],
        'tasa_ret_isr': tasas[1],
        'tasa_ret_iva': tasas[2],
    }
