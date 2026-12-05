#!/bin/sh
# Se ejecuta cada vez que arranca el contenedor.
set -e

# Archivos estáticos del panel de administración (idempotente).
# Si falla (ruta no escribible), NO se detiene el servicio: solo el admin se vería sin estilos.
if ! python manage.py collectstatic --noinput >/dev/null 2>&1; then
    echo "AVISO: collectstatic falló; el panel /admin podría verse sin estilos." >&2
fi

# OJO: aquí NO se ejecuta 'migrate' a propósito. Las migraciones se aplican a mano, con
# respaldo previo, usando:  docker compose run --rm backend python manage.py migrate

exec "$@"
