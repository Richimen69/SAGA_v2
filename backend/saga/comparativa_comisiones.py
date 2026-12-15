# saga/comparativa_comisiones.py
"""
Comparativa del reporte de comisiones contra el estado de cuenta que manda cada afianzadora (Excel).

La afianzadora trae "No. Fianza" y "No. Inclusion" en columnas separadas; el sistema guarda el número de
fianza como "<fianza>-<inclusión>" (por ejemplo 2566030-9008) y, si no hay inclusión (0), solo "<fianza>".
La comparación se hace SIEMPRE por ese número de fianza:

  faltan en el sistema  = vienen en el archivo y no están en el reporte
  sobran en el sistema  = están en el reporte y no vienen en el archivo
  coinciden             = están en los dos; se marca si la comisión total o el número de renglones difieren
"""
import io
import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import openpyxl
from rest_framework.exceptions import ValidationError

from .models import Tramite

MAX_ARCHIVOS = 10
MAX_BYTES = 5 * 1024 * 1024
TOLERANCIA = Decimal('0.01')
CENTAVO = Decimal('0.01')


def _q2(valor):
    return Decimal(valor).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def _texto(valor):
    return unicodedata.normalize('NFD', str(valor or '')).encode('ascii', 'ignore').decode().lower().strip()


def _encabezado(valor):
    """'No. Inclusión ' -> 'no. inclusion' (sin acentos, minúsculas, espacios simples)."""
    return re.sub(r'\s+', ' ', _texto(valor))


def _numero_texto(valor):
    """2812052 / 2812052.0 / '2812052' -> '2812052'. Vacío o ilegible -> ''."""
    if valor is None:
        return ''
    if isinstance(valor, bool):
        return ''
    if isinstance(valor, (int, float)):
        return str(int(valor)) if float(valor).is_integer() else str(valor)
    return str(valor).strip()


def clave_fianza(fianza, inclusion=None):
    """'2566030' + 9008 -> '2566030-9008'; inclusión 0 o vacía -> '2566030'."""
    base = _numero_texto(fianza)
    if not base:
        return ''
    base = re.sub(r'\s+', '', base).upper()
    inc = re.sub(r'\s+', '', _numero_texto(inclusion))
    return base if inc in ('', '0') else f'{base}-{inc}'


def clave_sistema(numero_fianza):
    """Normaliza lo guardado en el sistema: sin espacios, mayúsculas y sin '-0' al final."""
    clave = re.sub(r'\s+', '', _numero_texto(numero_fianza)).upper()
    return re.sub(r'-0+$', '', clave)


def _decimal(valor):
    try:
        return _q2(Decimal(str(valor if valor not in (None, '') else 0)))
    except (InvalidOperation, ValueError):
        return Decimal('0.00')


COLUMNAS = {
    'fianza': ('no. fianza', 'no fianza', 'fianza'),
    'inclusion': ('no. inclusion', 'no inclusion', 'inclusion'),
    'fiado': ('fiado',),
    'movimiento': ('mov.', 'mov', 'movimiento'),
    'prima': ('prima total',),
    'comision': ('comision',),
    'gastos': ('gtos. exp.', 'gtos exp.', 'gastos de expedicion'),
    'pp': ('comision p.p.', 'comision pp'),
    'total': ('com total', 'comision total'),
}


def leer_archivo(archivo):
    """Renglones de un estado de cuenta: [{clave, fianza, inclusion, fiado, movimiento, prima, comision, ..., total}]."""
    nombre = getattr(archivo, 'name', 'archivo')
    if not str(nombre).lower().endswith('.xlsx'):
        raise ValidationError({'archivos': f'"{nombre}" no es un Excel .xlsx.'})
    if archivo.size > MAX_BYTES:
        raise ValidationError({'archivos': f'"{nombre}" pesa más de {MAX_BYTES // (1024 * 1024)} MB.'})
    try:
        libro = openpyxl.load_workbook(io.BytesIO(archivo.read()), data_only=True, read_only=True)
    except Exception:
        raise ValidationError({'archivos': f'No se pudo leer "{nombre}": el archivo está dañado o no es un Excel válido.'})

    try:
        hoja = libro.worksheets[0]
        renglones = list(hoja.iter_rows(values_only=True))
    finally:
        libro.close()

    # Fila de encabezados: la que contiene "No. Fianza"
    fila_enc, mapa = None, {}
    for i, fila in enumerate(renglones[:40]):
        encabezados = [_encabezado(c) for c in fila]
        if any(h in COLUMNAS['fianza'] for h in encabezados):
            fila_enc = i
            for campo, nombres in COLUMNAS.items():
                for j, h in enumerate(encabezados):
                    if h in nombres:
                        mapa.setdefault(campo, j)
            break
    if fila_enc is None or 'fianza' not in mapa:
        raise ValidationError({'archivos': f'En "{nombre}" no se encontró la columna "No. Fianza". ¿Es el estado de cuenta de la afianzadora?'})

    def celda(fila, campo):
        j = mapa.get(campo)
        return fila[j] if j is not None and j < len(fila) else None

    salida = []
    for n, fila in enumerate(renglones[fila_enc + 1:], start=fila_enc + 2):
        clave = clave_fianza(celda(fila, 'fianza'), celda(fila, 'inclusion'))
        if not clave:
            continue   # renglones vacíos y el bloque de totales (no tienen número de fianza)
        salida.append({
            'archivo': nombre, 'fila': n, 'clave': clave,
            'fiado': str(celda(fila, 'fiado') or '').strip(),
            'movimiento': str(celda(fila, 'movimiento') or '').strip(),
            'prima': _decimal(celda(fila, 'prima')),
            'comision': _decimal(celda(fila, 'comision')),
            'gastos': _decimal(celda(fila, 'gastos')),
            'pp': _decimal(celda(fila, 'pp')),
            'total': _decimal(celda(fila, 'total')),
        })
    if not salida:
        raise ValidationError({'archivos': f'"{nombre}" no trae renglones con número de fianza.'})
    return salida


def _suma(filas, campo):
    return _q2(sum((f[campo] for f in filas), Decimal('0.00')))


def _motivos(claves, desde, hasta, afianzadora_id):
    """Para las fianzas del archivo que no están en el reporte: por qué (existe en el sistema pero fuera, o no existe)."""
    from django.db.models import Q
    bases = sorted({c.split('-')[0] for c in claves})[:500]
    if not bases:
        return {}
    filtro = Q()
    for b in bases:
        filtro |= Q(numero_fianza__icontains=b)
    por_clave = {}
    for t in Tramite.objects.filter(filtro).select_related('movimiento').values(
        'folio', 'numero_fianza', 'fecha_pago', 'afianzadora_id', 'movimiento__nombre',
    ):
        por_clave.setdefault(clave_sistema(t['numero_fianza']), []).append(t)

    motivos = {}
    for clave in claves:
        candidatos = por_clave.get(clave, [])
        if not candidatos:
            motivos[clave] = {'folio': '', 'motivo': 'No existe en el sistema con ese número de fianza.'}
            continue
        t = candidatos[0]
        folio = t['folio'] or 'S/F'
        pago = t['fecha_pago']
        if pago is None:
            texto = f'Existe (folio {folio}) pero no tiene fecha de pago.'
        elif not (desde <= pago <= hasta):
            texto = f'Existe (folio {folio}) con fecha de pago {pago.strftime("%d/%m/%Y")}, fuera del periodo.'
        elif afianzadora_id and t['afianzadora_id'] != afianzadora_id:
            texto = f'Existe (folio {folio}) en otra afianzadora.'
        else:
            texto = (f'Existe (folio {folio}, {t["movimiento__nombre"] or "sin movimiento"}) pero no entra al reporte: '
                     'su ramo y movimiento no están parametrizados, o es de un agente que se ignora.')
        motivos[clave] = {'folio': folio, 'motivo': texto}
    return motivos


def comparar(reporte, renglones_archivo, desde, hasta, afianzadora_id=None):
    """`reporte` = reporte_comisiones(..., detalle=True); `renglones_archivo` = renglones leídos con leer_archivo."""
    sistema, sin_numero = {}, []
    for d in reporte.get('detalle', []):
        clave = clave_sistema(d.get('numero_fianza'))
        if clave:
            sistema.setdefault(clave, []).append(d)
        else:
            sin_numero.append(d)

    archivo = {}
    for r in renglones_archivo:
        archivo.setdefault(r['clave'], []).append(r)

    faltan_claves = sorted(set(archivo) - set(sistema))
    motivos = _motivos(faltan_claves, desde, hasta, afianzadora_id)

    faltan = []
    for clave in faltan_claves:
        filas = archivo[clave]
        faltan.append({
            'numero_fianza': clave,
            'fiado': filas[0]['fiado'],
            'movimientos': ', '.join(dict.fromkeys(f['movimiento'] for f in filas if f['movimiento'])),
            'renglones': len(filas),
            'prima_total': _suma(filas, 'prima'),
            'comision_total_archivo': _suma(filas, 'total'),
            'archivos': ', '.join(dict.fromkeys(f['archivo'] for f in filas)),
            'folio_sistema': motivos[clave]['folio'],
            'motivo': motivos[clave]['motivo'],
        })

    sobran = []
    for clave in sorted(set(sistema) - set(archivo)):
        filas = sistema[clave]
        sobran.append({
            'numero_fianza': clave,
            'folio': ', '.join(dict.fromkeys(f['folio'] for f in filas)),
            'cliente_nombre': filas[0]['cliente_nombre'],
            'movimientos': ', '.join(dict.fromkeys(f['movimiento_nombre'] for f in filas)),
            'renglones': len(filas),
            'fecha_pago': filas[0]['fecha_pago'],
            'prima_total': _suma(filas, 'prima_total'),
            'comision_total_sistema': _suma(filas, 'comision_total'),
        })

    coinciden = []
    for clave in sorted(set(archivo) & set(sistema)):
        a, s = archivo[clave], sistema[clave]
        total_a, total_s = _suma(a, 'total'), _suma(s, 'comision_total')
        diferencia = _q2(total_s - total_a)
        distinto_importe = abs(diferencia) > TOLERANCIA
        distinto_conteo = len(a) != len(s)
        coinciden.append({
            'numero_fianza': clave,
            'folio': ', '.join(dict.fromkeys(f['folio'] for f in s)),
            'cliente_nombre': s[0]['cliente_nombre'],
            'movimientos_sistema': ', '.join(dict.fromkeys(f['movimiento_nombre'] for f in s)),
            'movimientos_archivo': ', '.join(dict.fromkeys(f['movimiento'] for f in a if f['movimiento'])),
            'renglones_sistema': len(s),
            'renglones_archivo': len(a),
            'comision_total_sistema': total_s,
            'comision_total_archivo': total_a,
            'diferencia': diferencia,
            'difiere': distinto_importe or distinto_conteo,
            'motivo_diferencia': ' · '.join(filter(None, [
                'Comisión total distinta' if distinto_importe else '',
                'Distinto número de renglones' if distinto_conteo else '',
            ])),
        })

    resumen = {
        'fianzas_archivo': len(archivo),
        'fianzas_sistema': len(sistema),
        'coinciden': len(coinciden),
        'con_diferencia': sum(1 for c in coinciden if c['difiere']),
        'faltan_en_sistema': len(faltan),
        'sobran_en_sistema': len(sobran),
        'sistema_sin_numero': len(sin_numero),
        'comision_total_archivo': _suma(renglones_archivo, 'total'),
        'comision_total_sistema': _q2(sum((Decimal(str(d['comision_total'])) for d in reporte.get('detalle', [])), Decimal('0.00'))),
    }
    return {
        'desde': desde.isoformat(), 'hasta': hasta.isoformat(), 'afianzadora_id': afianzadora_id,
        'resumen': resumen,
        'faltan_en_sistema': faltan,
        'sobran_en_sistema': sobran,
        'coinciden': coinciden,
        'sistema_sin_numero': [
            {'folio': d['folio'], 'cliente_nombre': d['cliente_nombre'], 'movimiento': d['movimiento_nombre'],
             'comision_total': d['comision_total']} for d in sin_numero
        ],
    }


def a_json(resultado):
    """Decimales -> números y fechas -> texto, para el frontend."""
    def conv(v):
        if isinstance(v, Decimal):
            return float(v)
        if hasattr(v, 'isoformat'):
            return v.isoformat()
        if isinstance(v, dict):
            return {k: conv(x) for k, x in v.items()}
        if isinstance(v, list):
            return [conv(x) for x in v]
        return v
    return conv(resultado)
