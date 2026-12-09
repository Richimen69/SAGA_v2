# rpp/validadores.py
import re
import xml.etree.ElementTree as ET

from rest_framework.exceptions import ValidationError

MAX_BYTES = 15 * 1024 * 1024


def _leer(archivo, campo):
    if archivo.size > MAX_BYTES:
        raise ValidationError({campo: 'El archivo excede 15 MB.'})
    archivo.seek(0)
    datos = archivo.read()
    archivo.seek(0)
    return datos


def validar_pdf(archivo, campo):
    if not archivo.name.lower().endswith('.pdf') or not _leer(archivo, campo).lstrip()[:5] == b'%PDF-':
        raise ValidationError({campo: 'Debe ser un archivo PDF válido.'})


def validar_xml(archivo, campo):
    datos = _leer(archivo, campo)
    if not archivo.name.lower().endswith('.xml'):
        raise ValidationError({campo: 'Debe ser un archivo XML.'})
    # Evita expansión de entidades (billion laughs / XXE)
    if re.search(rb'<!(DOCTYPE|ENTITY)', datos, re.I):
        raise ValidationError({campo: 'El XML no puede contener DOCTYPE ni entidades.'})
    try:
        ET.fromstring(datos)
    except ET.ParseError:
        raise ValidationError({campo: 'El XML no es válido.'})


def validar_pdf_o_imagen(archivo, campo):
    """Comprobante de pago: PDF, JPG o PNG."""
    datos = _leer(archivo, campo)
    ok = datos.lstrip()[:5] == b'%PDF-' or datos[:3] == b'\xff\xd8\xff' or datos[:8] == b'\x89PNG\r\n\x1a\n'
    if not ok:
        raise ValidationError({campo: 'El comprobante debe ser PDF, JPG o PNG.'})
