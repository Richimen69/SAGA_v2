"""
saga/mfa.py  (archivo NUEVO)

Verificación en dos pasos (TOTP) para SAGA, compatible con el login JWT.

Flujo:
  1. POST /api/login/  usuario + contraseña
       - sin MFA activo  -> tokens como siempre
       - con MFA activo  -> {"mfa_required": true, "mfa_token": "..."}   (sin tokens todavía)
  2. POST /api/login/mfa/  {"mfa_token": "...", "code": "123456"}  -> tokens
  3. Activación (usuario ya con sesión):
       POST /api/mfa/configurar/   -> {"otpauth_url", "secret"}   (se dibuja un QR)
       POST /api/mfa/confirmar/    {"code": "123456"} -> {"backup_codes": [...]}  (se muestran UNA vez)
"""
from base64 import b32encode

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

SALT = "saga-mfa-login"
MFA_TOKEN_SEGUNDOS = 300  # el paso 1 -> paso 2 debe hacerse en 5 minutos


# --------------------------------------------------------------------------
# Límites de intentos (la tasa vive aquí: no depende de settings.py)
# --------------------------------------------------------------------------
class MfaLoginThrottle(AnonRateThrottle):
    scope = "mfa_login"
    THROTTLE_RATES = {"mfa_login": "10/min"}


class MfaSetupThrottle(UserRateThrottle):
    scope = "mfa_setup"
    THROTTLE_RATES = {"mfa_setup": "20/hour"}


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------
def debe_tener_mfa(user):
    """Política: ¿este usuario está obligado a usar MFA? (activar con MFA_OBLIGATORIO_ADMINS=True)."""
    return bool(
        getattr(settings, "MFA_OBLIGATORIO_ADMINS", False)
        and (user.is_staff or user.is_superuser)
    )


def dispositivo_confirmado(user):
    return TOTPDevice.objects.filter(user=user, confirmed=True).first()


def tiene_mfa(user):
    return dispositivo_confirmado(user) is not None


def respuesta_si_requiere_mfa(user):
    """Para el login: si el usuario tiene MFA, devuelve el paso intermedio (y NO los tokens)."""
    if not tiene_mfa(user):
        return None
    return {
        "mfa_required": True,
        "mfa_token": signing.dumps({"uid": user.pk}, salt=SALT),
    }


def banderas_mfa(user):
    """Datos extra para el frontend (por ejemplo, forzar la configuración a administradores)."""
    activo = tiene_mfa(user)
    return {"mfa_enabled": activo, "mfa_setup_required": debe_tener_mfa(user) and not activo}


def verificar_codigo(user, codigo):
    """Acepta el código de la app o un código de respaldo (de un solo uso)."""
    codigo = str(codigo or "").strip().replace(" ", "")
    if not codigo:
        return False
    dispositivo = dispositivo_confirmado(user)
    if dispositivo and dispositivo.verify_token(codigo):
        return True
    respaldo = StaticDevice.objects.filter(user=user, confirmed=True).first()
    return bool(respaldo and respaldo.verify_token(codigo.lower()))


def tokens_para(user):
    refresh = RefreshToken.for_user(user)
    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
        "user": {"id": user.id, "username": user.username, "email": user.email},
        **banderas_mfa(user),
    }


# --------------------------------------------------------------------------
# Vistas
# --------------------------------------------------------------------------
class MfaLoginView(APIView):
    """Paso 2 del login: valida el código y entrega los tokens."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [MfaLoginThrottle]

    def post(self, request):
        try:
            datos = signing.loads(
                str(request.data.get("mfa_token") or ""),
                salt=SALT,
                max_age=MFA_TOKEN_SEGUNDOS,
            )
        except signing.BadSignature:
            return Response(
                {"detail": "La verificación venció. Inicia sesión de nuevo."}, status=400
            )
        user = get_user_model().objects.filter(pk=datos.get("uid"), is_active=True).first()
        if not user or not verificar_codigo(user, request.data.get("code")):
            return Response({"detail": "Código incorrecto."}, status=400)
        return Response(tokens_para(user))


class MfaConfigurarView(APIView):
    """GET: estado. POST: inicia la activación (devuelve el QR/secreto)."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [MfaSetupThrottle]

    def get(self, request):
        return Response(banderas_mfa(request.user))

    def post(self, request):
        if tiene_mfa(request.user):
            return Response({"detail": "La verificación en dos pasos ya está activa."}, status=400)
        TOTPDevice.objects.filter(user=request.user, confirmed=False).delete()
        dispositivo = TOTPDevice.objects.create(user=request.user, name="SAGA", confirmed=False)
        return Response(
            {
                "otpauth_url": dispositivo.config_url,
                "secret": b32encode(dispositivo.bin_key).decode(),
            }
        )


class MfaConfirmarView(APIView):
    """Confirma la activación con un primer código y entrega los códigos de respaldo."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [MfaSetupThrottle]

    def post(self, request):
        dispositivo = TOTPDevice.objects.filter(user=request.user, confirmed=False).first()
        codigo = str(request.data.get("code") or "").strip().replace(" ", "")
        if not dispositivo or not dispositivo.verify_token(codigo):
            return Response({"detail": "Código incorrecto."}, status=400)

        dispositivo.confirmed = True
        dispositivo.save()

        StaticDevice.objects.filter(user=request.user).delete()
        respaldo = StaticDevice.objects.create(user=request.user, name="Respaldo", confirmed=True)
        codigos = [StaticToken.random_token() for _ in range(10)]
        for c in codigos:
            StaticToken.objects.create(device=respaldo, token=c)
        return Response({"backup_codes": codigos})