from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import (ConfiguracionCorreoRPP, ParametrosFiscalesRPP, AfianzadoraRPP, CostoMunicipioRPP, EstadoRPP, MunicipioRPP, OficinaRPP,
                     LoteRPP, TiempoEntregaRPP, TipoTramiteRPP, TramiteRPP)


class OficinaInline(admin.TabularInline):
    model = OficinaRPP
    extra = 0


@admin.register(AfianzadoraRPP)
class AfianzadoraRPPAdmin(SimpleHistoryAdmin):
    inlines = [OficinaInline]
    list_display = ['nombre', 'es_local', 'maneja_oficinas', 'correo', 'activo']
    search_fields = ['nombre']


class TiempoInline(admin.TabularInline):
    model = TiempoEntregaRPP
    extra = 1


class CostoMunicipioInline(admin.TabularInline):
    model = CostoMunicipioRPP
    extra = 1
    autocomplete_fields = ['municipio']


class MunicipioInline(admin.TabularInline):
    model = MunicipioRPP
    extra = 0


@admin.register(EstadoRPP)
class EstadoRPPAdmin(SimpleHistoryAdmin):
    list_display = ['nombre', 'activo']
    search_fields = ['nombre']
    inlines = [MunicipioInline]


@admin.register(MunicipioRPP)
class MunicipioRPPAdmin(SimpleHistoryAdmin):
    list_display = ['nombre', 'estado']
    list_filter = ['estado']
    search_fields = ['nombre']


@admin.register(TipoTramiteRPP)
class TipoTramiteRPPAdmin(SimpleHistoryAdmin):
    list_display = ['nombre', 'costo_base', 'activo']
    inlines = [TiempoInline, CostoMunicipioInline]


@admin.register(TramiteRPP)
class TramiteRPPAdmin(SimpleHistoryAdmin):
    list_display = ['folio_registral', 'nombre_cliente', 'afianzadora', 'estatus', 'total', 'fecha_creacion']
    list_filter = ['estatus', 'afianzadora']
    search_fields = ['folio_registral', 'nombre_cliente']


@admin.register(LoteRPP)
class LoteRPPAdmin(SimpleHistoryAdmin):
    list_display = ['id', 'afianzadora', 'estatus', 'fecha_envio_correo', 'fecha_creacion']
    list_filter = ['estatus', 'afianzadora']


@admin.register(ParametrosFiscalesRPP)
class ParametrosFiscalesRPPAdmin(SimpleHistoryAdmin):
    list_display = ['__str__', 'tasa_iva', 'retencion_isr', 'retencion_iva']


@admin.register(ConfiguracionCorreoRPP)
class ConfiguracionCorreoRPPAdmin(SimpleHistoryAdmin):
    list_display = ['__str__', 'remitente_nombre', 'remitente_correo', 'reply_to']
