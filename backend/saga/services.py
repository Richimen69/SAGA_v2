import secrets

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone


def solicitar_aceptacion(compromiso, email):
    if compromiso.aceptacion_estado == "ACEPTADO":
        return

    if not compromiso.token_aceptacion:
        compromiso.token_aceptacion = secrets.token_urlsafe(32)
    compromiso.email_cliente = email
    compromiso.aceptacion_estado = "PENDIENTE"
    compromiso.fecha_envio_aceptacion = timezone.now()
    compromiso.save(update_fields=[
        "email_cliente", "aceptacion_estado",
        "token_aceptacion", "fecha_envio_aceptacion",
    ])

    url = f"{settings.FRONTEND_URL}/aceptar-compromiso/{compromiso.token_aceptacion}"
    t = compromiso.tramite
    mensaje = (
        f"Hola,\n\nTe pedimos confirmar el siguiente compromiso del folio {t.folio}:\n\n"
        f"{compromiso.observaciones or 'Sin descripción'}\n"
        f"Fecha compromiso: {compromiso.fecha_vencimiento or 'Sin fecha'}\n\n"
        f"Para aceptarlo entra a este enlace:\n{url}\n\n"
        f"Si no esperabas este correo, puedes ignorarlo."
    )
    transaction.on_commit(lambda: send_mail(
        subject=f"Confirmación de compromiso · Folio {t.folio}",
        message=mensaje,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email],
    ))