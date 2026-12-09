# rpp/storage.py
from django.core.files.storage import default_storage, storages
from django.conf import settings


def rpp_storage():
    """
    Storage de los archivos del RPP (documentos, certificados, facturas, comprobantes).

    Si en settings.STORAGES existe la entrada "rpp" se usa esa (bucket PRIVADO con URLs firmadas,
    distinto al bucket público de tickets). Si no existe, usa el storage por defecto.
    """
    if 'rpp' in getattr(settings, 'STORAGES', {}):
        return storages['rpp']
    return default_storage
