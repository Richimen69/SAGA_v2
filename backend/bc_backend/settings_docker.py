"""
Configuración para contenedores (ambiente de pruebas y, más adelante, producción).

Hereda de settings.py (que sí está en Git) y sobrescribe lo que cambia por ambiente leyendo
VARIABLES DE ENTORNO. Los secretos NO tienen valor por defecto: si falta uno, el servicio no
arranca y el mensaje dice cuál es. Así nunca se usan credenciales de producción por accidente.
"""
import os

from django.core.exceptions import ImproperlyConfigured

from .settings import *  # noqa: F401,F403  (base versionada)


def _requerida(nombre):
    valor = os.environ.get(nombre, "")
    if not valor:
        raise ImproperlyConfigured(f"Falta la variable de entorno obligatoria: {nombre}")
    return valor


def _lista(nombre, requerida=False):
    valores = [v.strip() for v in os.environ.get(nombre, "").split(",") if v.strip()]
    if requerida and not valores:
        raise ImproperlyConfigured(f"Falta la variable de entorno obligatoria: {nombre}")
    return valores


def _entero(nombre, defecto):
    try:
        return int(os.environ.get(nombre, defecto))
    except ValueError:
        raise ImproperlyConfigured(f"{nombre} debe ser un número entero")


def _bool(nombre, defecto):
    valor = os.environ.get(nombre)
    return defecto if valor is None else valor.strip().lower() in ("1", "true", "si", "sí", "yes")


# --- Básicos --------------------------------------------------------------------------------
DEBUG = False
SECRET_KEY = _requerida("DJANGO_SECRET_KEY")
# Incluye 127.0.0.1 y localhost: el healthcheck del contenedor usa esa dirección interna.
ALLOWED_HOSTS = _lista("ALLOWED_HOSTS", requerida=True)
CSRF_TRUSTED_ORIGINS = _lista("CSRF_TRUSTED_ORIGINS")
CORS_ALLOWED_ORIGINS = _lista("CORS_ALLOWED_ORIGINS")

# --- Bases de datos (todo desde el entorno; en pruebas: una base propia, NO la de producción) ---
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _requerida("DB_NAME"),
        "USER": _requerida("DB_USER"),
        "PASSWORD": _requerida("DB_PASSWORD"),
        "HOST": _requerida("DB_HOST"),
        "PORT": os.environ.get("DB_PORT", "5432"),
    },
    "legacy": {
        **DATABASES["legacy"],  # conserva ENGINE y OPTIONS de settings.py
        "NAME": _requerida("LEGACY_DB_NAME"),
        "USER": _requerida("LEGACY_DB_USER"),
        "PASSWORD": _requerida("LEGACY_DB_PASSWORD"),
        "HOST": _requerida("LEGACY_DB_HOST"),
        "PORT": os.environ.get("LEGACY_DB_PORT", "3306"),
    },
}

# --- Detrás de dos Nginx (el del servidor y el del contenedor) ---------------------------------
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = _bool("SECURE_SSL_REDIRECT", True)
SESSION_COOKIE_SECURE = _bool("COOKIES_SEGURAS", True)
CSRF_COOKIE_SECURE = _bool("COOKIES_SEGURAS", True)
# HSTS: déjalo en 0 en pruebas. En producción súbelo (31536000) solo cuando todo funcione con HTTPS.
SECURE_HSTS_SECONDS = _entero("HSTS_SEGUNDOS", 0)
# Para que el límite de peticiones cuente por IP real: servidor + contenedor = 2 proxies.
# Mismo comportamiento que settings_prod.py: SIN throttle global (solo el scope
# "login", que se aplica en la vista). Con el throttle anon global del settings.py
# base (60/hora por IP) el dashboard del SBC recibiria 429 tras ~20 recargas.
_rf = {**REST_FRAMEWORK, "NUM_PROXIES": _entero("NUM_PROXIES", 2)}
_rf.pop("DEFAULT_THROTTLE_CLASSES", None)
# Seguridad de la API: todo exige login, salvo las vistas que declaran AllowAny a proposito
# (login, MFA del login y aceptacion publica de compromisos). Ademas del JWT se acepta el
# "Token" estatico del SBC, pero limitado a 3 rutas de solo lectura (saga/permisos.py).
_rf["DEFAULT_AUTHENTICATION_CLASSES"] = (
    "rest_framework_simplejwt.authentication.JWTAuthentication",
    "rest_framework.authentication.TokenAuthentication",
)
_rf["DEFAULT_PERMISSION_CLASSES"] = (
    "rest_framework.permissions.IsAuthenticated",
    "saga.permisos.TokenSoloSBC",
)
_rf["DEFAULT_THROTTLE_RATES"] = {"anon": "60/hour", "user": "5000/hour", "login": "10/min"}
REST_FRAMEWORK = _rf

from corsheaders.defaults import default_headers  # noqa: E402
CORS_ALLOW_HEADERS = list(default_headers) + ["authorization"]

# --- Enlaces de los correos (aceptación de compromisos): el dominio de ESTE ambiente -------------
FRONTEND_URL = os.environ.get("FRONTEND_URL", FRONTEND_URL)  # noqa: F405

# --- Estáticos del admin (los recopila docker-entrypoint.sh en un volumen) ---------------------
STATIC_ROOT = os.environ.get("STATIC_ROOT", "/app/staticfiles")