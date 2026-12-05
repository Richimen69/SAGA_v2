# saga/excel_tramites.py
"""
Filas del Excel de trámites (lo que consume el frontend para descargar por mes).

Mismas reglas que las cifras del dashboard, con una diferencia: las anulaciones SÍ aparecen
en el listado, pero con prima 0, así ninguna suma del archivo se ve afectada por ellas.
"""
from django.utils import timezone

from .metas_views import MOVIMIENTOS_ANULACION, tramites_para_ventas


def prima_para_excel(movimiento_id, prima_total):
    """Prima que se muestra en el Excel: 0 para las anulaciones."""
    if movimiento_id in MOVIMIENTOS_ANULACION:
        return 0.0
    return float(prima_total or 0)


def tramites_para_excel(desde=None, hasta=None, afianzadora_nombre=None, hoy=None):
    qs = tramites_para_ventas(incluir_anulaciones=True)  # reglas de venta + agentes ignorados
    if desde and hasta:
        qs = qs.filter(fecha_termino__range=[desde, hasta])
    else:
        qs = qs.filter(fecha_termino__year=(hoy or timezone.localdate()).year)
    if afianzadora_nombre:
        qs = qs.filter(afianzadora_nombre=afianzadora_nombre)
    return qs


def filas_excel(desde=None, hasta=None, afianzadora_nombre=None, hoy=None):
    crudos = tramites_para_excel(desde, hasta, afianzadora_nombre, hoy).values(
        'folio', 'cliente_nombre', 'afianzadora_nombre', 'prima_total', 'fecha_termino',
        'fecha', 'estatus__nombre', 'numero_fianza', 'beneficiario_nombre',
        'movimiento__nombre', 'movimiento_id', 'estatus_pago',
    )
    return [
        {
            'Folio': t['folio'] or 'S/F',
            'Fecha de término': t['fecha_termino'].strftime('%Y-%m-%d') if t['fecha_termino'] else '',
            'Fianza': t['numero_fianza'] or '',
            'Cliente': t['cliente_nombre'] or '',
            'Beneficiario': t['beneficiario_nombre'] or '',
            'Afianzadora': t['afianzadora_nombre'] or '',
            'Prima total': prima_para_excel(t['movimiento_id'], t['prima_total']),
            'Movimiento': t['movimiento__nombre'] or '',
            'Estatus Pago': t['estatus_pago'] or '',
            'Estatus': t['estatus__nombre'] or '',
        }
        for t in crudos
    ]