from django.core.mail.backends.base import BaseEmailBackend


class BackendQueFalla(BaseEmailBackend):
    """Solo para pruebas: simula Resend caído."""
    def send_messages(self, email_messages):
        raise RuntimeError('boom')
