# rpp/correo.py
"""
Envío de correos del RPP con el backend de correo de Django (Resend).

A diferencia de solicitar_aceptacion (on_commit, dispara y olvida), aquí el envío es SÍNCRONO:
si falla, la vista lo sabe y NO avanza el estatus del trámite.
"""
import logging
import re

from django.conf import settings
from django.core.mail import EmailMessage

logger = logging.getLogger(__name__)

PLANTILLA_ASUNTO = 'Certificados RPP · {{cantidad}} trámite(s) · Folio(s) {{folio_registral}}'
PLANTILLA_CUERPO = (
    'Hola {{nombre_persona}},\n\n'
    'Adjuntamos la documentación de {{cantidad}} trámite(s):\n\n{{detalle}}\n\nSaludos.'
)
_VAR = re.compile(r'{{\s*(\w+)\s*}}')


class ErrorEnvioCorreo(Exception):
    pass


def variables(lote):
    """
    Variables para las plantillas. Con varios trámites, folio_registral / nombre_cliente / etc.
    traen los valores separados por coma (sin repetir); `detalle` trae una línea por trámite.
    """
    a = lote.afianzadora
    ts = list(lote.tramites.select_related('tipo_tramite', 'estado', 'municipio', 'oficina').order_by('pk'))

    def unir(vals):
        vistos = []
        for v in vals:
            if v and v not in vistos:
                vistos.append(v)
        return ', '.join(vistos)

    return {
        'nombre_persona': a.nombre_persona,
        'afianzadora': a.nombre,
        'cantidad': len(ts),
        'folio_registral': unir(t.folio_registral for t in ts),
        'nombre_cliente': unir(t.nombre_cliente for t in ts),
        'tipo_tramite': unir(t.tipo_tramite.nombre for t in ts),
        'direccion': unir(t.direccion for t in ts),
        'estado': unir(t.estado.nombre for t in ts),
        'municipio': unir(t.municipio.nombre for t in ts),
        'oficina': unir(t.oficina.nombre if t.oficina else '' for t in ts),
        'detalle': '\n'.join(f'- Folio {t.folio_registral} · {t.nombre_cliente} · {t.tipo_tramite.nombre}'
                             for t in ts),
    }


def render(texto, ctx):
    """Sustitución simple de {{variable}}; las desconocidas se dejan vacías. No ejecuta código."""
    return _VAR.sub(lambda m: str(ctx.get(m.group(1), '')), texto)


def _leer(f):
    f.open('rb')
    try:
        return f.name.rsplit('/', 1)[-1], f.read()
    finally:
        f.close()


def _adjuntos(lote, con_factura=None):
    """Certificado de cada trámite (nombre con el folio para no repetir) + factura PDF y XML si `con_factura`
    (por defecto: solo si la afianzadora NO es local; en las locales la factura va en su propio correo)."""
    if con_factura is None:
        con_factura = not lote.afianzadora.es_local
    usados = set()
    for t in lote.tramites.order_by('pk'):
        if not t.certificado:
            raise ErrorEnvioCorreo(f'Falta el certificado del folio {t.folio_registral}.')
        nombre, contenido = _leer(t.certificado)
        folio = re.sub(r'[^\w.-]+', '_', t.folio_registral)
        nombre = f'{folio}_{nombre}'
        n = 2
        while nombre in usados:
            nombre = f'{folio}_{n}_{nombre.split("_", 1)[-1]}'
            n += 1
        usados.add(nombre)
        yield nombre, contenido
    if con_factura:
        for campo in ('factura_pdf', 'factura_xml'):
            f = getattr(lote, campo)
            if not f:
                raise ErrorEnvioCorreo(f'Falta el archivo: {campo}.')
            yield _leer(f)


def enviar_lote(lote):
    """Envía UN correo con todos los adjuntos del lote. Lanza ErrorEnvioCorreo si algo falla."""
    a = lote.afianzadora
    ctx = variables(lote)
    asunto = render(a.plantilla_asunto or PLANTILLA_ASUNTO, ctx).replace('\n', ' ').strip()
    cuerpo = render(a.plantilla_correo or PLANTILLA_CUERPO, ctx)
    msg = EmailMessage(subject=asunto, body=cuerpo,
                       from_email=settings.DEFAULT_FROM_EMAIL, to=[a.correo])
    try:
        for nombre, contenido in _adjuntos(lote):
            msg.attach(nombre, contenido)
        msg.send(fail_silently=False)
    except ErrorEnvioCorreo:
        raise
    except Exception as exc:  # backend caído, API key inválida, etc.
        logger.exception('Falló el envío de correo RPP (lote %s)', lote.pk)
        raise ErrorEnvioCorreo(f'No se pudo enviar el correo a {a.correo}: {exc}') from exc
    return a.correo


def enviar_factura(lote):
    """
    Afianzadora LOCAL con factura: correo aparte, al correo capturado, con la factura (PDF+XML) Y el
    certificado de cada trámite. No usa la plantilla de la afianzadora (el destinatario es otro).
    """
    destino = lote.correo_factura
    ctx = variables(lote)
    msg = EmailMessage(
        subject=f'Factura y certificados RPP · {ctx["cantidad"]} trámite(s) · Folio(s) {ctx["folio_registral"]}',
        body=(f'Hola,\n\nAdjuntamos la factura y los certificados de los siguientes trámites:\n\n'
              f'{ctx["detalle"]}\n\nSaludos.'),
        from_email=settings.DEFAULT_FROM_EMAIL, to=[destino])
    try:
        for nombre, contenido in _adjuntos(lote, con_factura=True):
            msg.attach(nombre, contenido)
        msg.send(fail_silently=False)
    except ErrorEnvioCorreo:
        raise
    except Exception as exc:
        logger.exception('Falló el envío de factura RPP (lote %s)', lote.pk)
        raise ErrorEnvioCorreo(f'No se pudo enviar la factura a {destino}: {exc}') from exc
    return destino
