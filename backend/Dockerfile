# syntax=docker/dockerfile:1
# Backend SAGA (Django + gunicorn). Python 3.12 = la misma versión que corre hoy en producción.
# Todas las dependencias (psycopg2-binary, PyMySQL...) traen ruedas precompiladas: no hacen falta
# compiladores ni librerías del sistema, así que la imagen es pequeña y simple.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=bc_backend.settings_docker

RUN groupadd --system --gid 10001 saga \
 && useradd --system --uid 10001 --gid saga --no-create-home saga

WORKDIR /app
COPY requirements.txt .
# Si falla aquí con "No module named gunicorn": agrega  gunicorn==23.0.0  a requirements.txt
RUN pip install -r requirements.txt \
 && python -c "import django, gunicorn, psycopg2, pymysql; print('django', django.get_version(), '| gunicorn', gunicorn.__version__)"

COPY --chown=saga:saga . .
RUN chmod +x docker-entrypoint.sh \
 && mkdir -p /app/staticfiles \
 && chown saga:saga /app/staticfiles

USER saga
EXPOSE 8000

# "Sano" = el servidor responde con cualquier código menor a 500 (aunque sea 301 o 400).
# Se manda X-Forwarded-Proto para que la redirección a HTTPS no cuente como fallo.
HEALTHCHECK --interval=30s --timeout=6s --start-period=45s --retries=3 \
  CMD python -c "import http.client,sys; c=http.client.HTTPConnection('127.0.0.1',8000,timeout=5); c.request('GET','/admin/login/',headers={'X-Forwarded-Proto':'https'}); sys.exit(0 if c.getresponse().status<500 else 1)"

ENTRYPOINT ["./docker-entrypoint.sh"]
# Mismos parámetros que hoy en Supervisor (3 workers, timeout 120). Los registros salen por la consola.
CMD ["gunicorn", "bc_backend.wsgi:application", \
     "--workers", "3", "--bind", "0.0.0.0:8000", "--timeout", "120", \
     "--access-logfile", "-", "--error-logfile", "-", "--worker-tmp-dir", "/dev/shm"]
