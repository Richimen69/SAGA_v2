import logging

import sentry_sdk
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction

logger = logging.getLogger(__name__)


def enviar_correo(asunto, texto, destinatarios, html=None, reply_to=None):
    """Envía un correo después de que la transacción actual termine bien."""
    if isinstance(destinatarios, str):
        destinatarios = [destinatarios]

    def _enviar():
        try:
            msg = EmailMultiAlternatives(
                subject=asunto,
                body=texto,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=destinatarios,
                reply_to=reply_to,
            )
            if html:
                msg.attach_alternative(html, "text/html")
            msg.send()
        except Exception:
            logger.exception("No se pudo enviar el correo '%s'", asunto)
            sentry_sdk.capture_exception()

    transaction.on_commit(_enviar)