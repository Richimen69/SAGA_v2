# rpp/precios.py
from decimal import Decimal

from .models import CostoMunicipioRPP


def calcular_precio(tipo_tramite, tiempo_entrega, municipio=None):
    """Costo del trámite (el del municipio si existe; si no, el base) + recargo del tiempo de entrega."""
    costo = tipo_tramite.costo_base
    por_municipio = False
    if municipio is not None:
        especifico = CostoMunicipioRPP.objects.filter(tipo_tramite=tipo_tramite, municipio=municipio).first()
        if especifico:
            costo, por_municipio = especifico.costo, True
    recargo = tiempo_entrega.recargo if tiempo_entrega else Decimal('0')
    return {
        'costo_tramite': costo,
        'recargo_entrega': recargo,
        'total': costo + recargo,
        'costo_por_municipio': por_municipio,
    }
