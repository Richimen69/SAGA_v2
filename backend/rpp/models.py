# rpp/models.py
from decimal import Decimal

from django.conf import settings
from django.db import models
from simple_history.models import HistoricalRecords

from .storage import rpp_storage


class ParametrosFiscalesRPP(models.Model):
    """
    Parámetros de la fórmula de honorarios (un solo registro, editable por staff). Cada trámite y cada
    lote guardan la tasa con la que se calcularon: cambiar esto solo afecta a lo que se cree después.
    """
    tasa_iva = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal('0.16'),
                                   help_text='Fracción: 0.16 = 16 %.')
    retencion_isr = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal('0.10'),
                                        help_text='Sobre el subtotal. 0.10 = 10 %.')
    retencion_iva = models.DecimalField(max_digits=12, decimal_places=10, default=Decimal('0.6666666667'),
                                        help_text='Fracción DEL IVA que se retiene. 2/3 = 0.6666666667.')
    history = HistoricalRecords()

    class Meta:
        verbose_name = 'Parámetros fiscales RPP'
        verbose_name_plural = 'Parámetros fiscales RPP'

    @classmethod
    def actual(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return 'Parámetros fiscales RPP'


class ConfiguracionCorreoRPP(models.Model):
    """Remitente y firma de TODOS los correos del RPP (un solo registro, editable por staff)."""
    remitente_nombre = models.CharField(max_length=120, blank=True, default='')
    remitente_correo = models.EmailField(
        blank=True, default='',
        help_text='Debe ser de un dominio verificado en Resend. Vacío = DEFAULT_FROM_EMAIL.')
    reply_to = models.EmailField(blank=True, default='', help_text='A dónde llegan las respuestas.')
    bcc = models.EmailField(blank=True, default='', help_text='Copia oculta opcional de cada envío.')
    firma_html = models.TextField(blank=True, default='', help_text='Se agrega al final de cada correo.')
    history = HistoricalRecords()

    class Meta:
        verbose_name = 'Configuración de correo RPP'
        verbose_name_plural = 'Configuración de correo RPP'

    @classmethod
    def actual(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return 'Configuración de correo RPP'


class AfianzadoraRPP(models.Model):
    """Catálogo propio del RPP (independiente del catálogo legacy de afianzadoras)."""
    nombre = models.CharField(max_length=150, unique=True)
    maneja_oficinas = models.BooleanField(
        default=False, help_text='Si es True, el formulario del trámite muestra el campo Oficina.')
    es_local = models.BooleanField(
        default=False, help_text='No local: el correo lleva certificados + factura. '
                                 'Local: solo certificados; la factura es opcional y se manda aparte a un correo que se captura.')
    envia_correo = models.BooleanField(
        default=True, help_text='Si es False, el sistema NO manda correos a esta afianzadora '
                                '(los archivos se cargan y el flujo avanza igual).')
    correo = models.EmailField(blank=True, default='')
    nombre_persona = models.CharField(max_length=150, blank=True, default='')
    plantilla_asunto = models.CharField(max_length=200, blank=True, default='')
    plantilla_correo = models.TextField(
        blank=True, default='',
        help_text='Variables: {{nombre_persona}}, {{folio_registral}}, {{nombre_cliente}}, '
                  '{{afianzadora}}, {{tipo_tramite}}, {{direccion}}, {{estado}}, {{municipio}}, {{oficina}}.')
    activo = models.BooleanField(default=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ['nombre']
        verbose_name = 'Afianzadora RPP'
        verbose_name_plural = 'Afianzadoras RPP'

    def __str__(self):
        return self.nombre


class OficinaRPP(models.Model):
    """Oficina de una afianzadora (solo se usa si la afianzadora maneja_oficinas)."""
    afianzadora = models.ForeignKey(AfianzadoraRPP, on_delete=models.CASCADE, related_name='oficinas')
    nombre = models.CharField(max_length=150)
    activo = models.BooleanField(default=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ['afianzadora__nombre', 'nombre']
        constraints = [
            models.UniqueConstraint(fields=['afianzadora', 'nombre'], name='rpp_oficina_unica'),
        ]
        verbose_name = 'Oficina RPP'
        verbose_name_plural = 'Oficinas RPP'

    def __str__(self):
        return f'{self.nombre} ({self.afianzadora})'


class TipoTramiteRPP(models.Model):
    """Trámite solicitado (certificado de libertad de gravamen, etc.) con su costo base."""
    nombre = models.CharField(max_length=150, unique=True)
    costo_base = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'))
    activo = models.BooleanField(default=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ['nombre']
        verbose_name = 'Tipo de trámite RPP'
        verbose_name_plural = 'Tipos de trámite RPP'

    def __str__(self):
        return self.nombre


class EstadoRPP(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    activo = models.BooleanField(default=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ['nombre']
        verbose_name = 'Estado RPP'
        verbose_name_plural = 'Estados RPP'

    def __str__(self):
        return self.nombre


class MunicipioRPP(models.Model):
    estado = models.ForeignKey(EstadoRPP, on_delete=models.PROTECT, related_name='municipios')
    nombre = models.CharField(max_length=100)
    history = HistoricalRecords()

    class Meta:
        ordering = ['estado__nombre', 'nombre']
        constraints = [
            models.UniqueConstraint(fields=['estado', 'nombre'], name='rpp_municipio_unico'),
        ]
        verbose_name = 'Municipio RPP'
        verbose_name_plural = 'Municipios RPP'

    def __str__(self):
        return f'{self.nombre}, {self.estado}'


class CostoMunicipioRPP(models.Model):
    """Costo del trámite en un municipio. Si no existe, se usa costo_base."""
    tipo_tramite = models.ForeignKey(TipoTramiteRPP, on_delete=models.CASCADE, related_name='costos_municipio')
    municipio = models.ForeignKey(MunicipioRPP, on_delete=models.PROTECT, related_name='costos')
    costo = models.DecimalField(max_digits=12, decimal_places=2)
    history = HistoricalRecords()

    class Meta:
        ordering = ['municipio__estado__nombre', 'municipio__nombre']
        constraints = [
            models.UniqueConstraint(fields=['tipo_tramite', 'municipio'], name='rpp_costo_municipio_unico'),
        ]

    def __str__(self):
        return f'{self.tipo_tramite} · {self.municipio}'


class TiempoEntregaRPP(models.Model):
    """Tiempo de entrega de un trámite; su recargo se suma al costo."""
    tipo_tramite = models.ForeignKey(TipoTramiteRPP, on_delete=models.CASCADE, related_name='tiempos_entrega')
    nombre = models.CharField(max_length=100, help_text='Ej. Normal, Urgente, 24 horas')
    dias = models.PositiveIntegerField(default=0)
    recargo = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'))
    activo = models.BooleanField(default=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ['tipo_tramite', 'dias']
        constraints = [
            models.UniqueConstraint(fields=['tipo_tramite', 'nombre'], name='rpp_tiempo_unico'),
        ]

    def __str__(self):
        return f'{self.tipo_tramite} · {self.nombre}'


def ruta_documento(instance, filename):
    return f'rpp/documentos/{filename}'


def ruta_certificado(instance, filename):
    return f'rpp/{instance.pk}/certificado/{filename}'


def ruta_factura_pdf(instance, filename):
    return f'rpp/{instance.pk}/factura/{filename}'


def ruta_factura_xml(instance, filename):
    return f'rpp/{instance.pk}/factura/{filename}'


def ruta_comprobante(instance, filename):
    return f'rpp/{instance.pk}/comprobante/{filename}'


class LoteRPP(models.Model):
    """
    Envío por lote: varios trámites de UNA afianzadora, un solo correo con el certificado de cada
    trámite y una sola factura (PDF+XML). Un comprobante de pago cubre todo el lote.
    """
    ENVIO_PENDIENTE = 'ENVIO_PENDIENTE'   # archivos guardados pero el correo falló
    EN_ESPERA_PAGO = 'EN_ESPERA_PAGO'
    TERMINADO = 'TERMINADO'
    ESTATUS_CHOICES = [
        (ENVIO_PENDIENTE, 'Envío pendiente'),
        (EN_ESPERA_PAGO, 'En espera de pago'),
        (TERMINADO, 'Terminado'),
    ]

    afianzadora = models.ForeignKey(AfianzadoraRPP, on_delete=models.PROTECT, related_name='lotes')
    estatus = models.CharField(max_length=20, choices=ESTATUS_CHOICES, default=ENVIO_PENDIENTE, db_index=True)
    factura_pdf = models.FileField(upload_to=ruta_factura_pdf, storage=rpp_storage, blank=True, null=True)
    factura_xml = models.FileField(upload_to=ruta_factura_xml, storage=rpp_storage, blank=True, null=True)
    comprobante_pago = models.FileField(upload_to=ruta_comprobante, storage=rpp_storage, blank=True, null=True)
    # tasas con las que se calcula la factura del lote (snapshot al crearlo)
    tasa_iva = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal('0.16'))
    tasa_ret_isr = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal('0.10'))
    tasa_ret_iva = models.DecimalField(max_digits=12, decimal_places=10, default=Decimal('0.6666666667'))
    correo_factura = models.EmailField(
        blank=True, default='', help_text='Solo afianzadora local con factura: a quién se manda la factura.')
    correo_enviado_a = models.EmailField(blank=True, default='')
    fecha_envio_correo = models.DateTimeField(blank=True, null=True)
    error_envio = models.TextField(blank=True, default='')
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_terminado = models.DateTimeField(blank=True, null=True)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name='+')
    history = HistoricalRecords()

    class Meta:
        ordering = ['-fecha_creacion']
        verbose_name = 'Lote RPP'
        verbose_name_plural = 'Lotes RPP'

    def __str__(self):
        return f'Lote {self.pk} · {self.afianzadora}'


class TramiteRPP(models.Model):
    EN_PROCESO = 'EN_PROCESO'
    EN_ESPERA_PAGO = 'EN_ESPERA_PAGO'
    TERMINADO = 'TERMINADO'
    ESTATUS_CHOICES = [
        (EN_PROCESO, 'En proceso'),
        (EN_ESPERA_PAGO, 'En espera de pago'),
        (TERMINADO, 'Terminado'),
    ]

    # Formulario
    folio_registral = models.CharField(max_length=100, db_index=True)
    nombre_cliente = models.CharField(max_length=200)
    direccion = models.CharField(max_length=300)
    estado = models.ForeignKey(EstadoRPP, on_delete=models.PROTECT, related_name='tramites')
    municipio = models.ForeignKey(MunicipioRPP, on_delete=models.PROTECT, related_name='tramites')
    afianzadora = models.ForeignKey(AfianzadoraRPP, on_delete=models.PROTECT, related_name='tramites')
    oficina = models.ForeignKey(OficinaRPP, null=True, blank=True, on_delete=models.PROTECT, related_name='tramites')
    documento = models.FileField(upload_to=ruta_documento, storage=rpp_storage, blank=True, null=True)
    tipo_tramite = models.ForeignKey(TipoTramiteRPP, on_delete=models.PROTECT, related_name='tramites')
    tiempo_entrega = models.ForeignKey(TiempoEntregaRPP, on_delete=models.PROTECT, related_name='tramites')

    # Snapshot de precio (no cambia si luego se edita el catálogo)
    costo_tramite = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'))
    recargo_entrega = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'))
    total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'))   # BRUTO (subtotal)
    # Desglose fiscal (misma fórmula del Excel de honorarios); neto = lo que se deposita
    iva = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'))
    total_factura = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'))
    retencion_isr = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'))
    retencion_iva = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'))
    neto = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'))
    # tasas con las que se calculó (snapshot de ParametrosFiscalesRPP)
    tasa_iva = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal('0.16'))
    tasa_ret_isr = models.DecimalField(max_digits=7, decimal_places=4, default=Decimal('0.10'))
    tasa_ret_iva = models.DecimalField(max_digits=12, decimal_places=10, default=Decimal('0.6666666667'))
    costo_por_municipio = models.BooleanField(
        default=False, help_text='True si el costo vino de un costo específico del municipio.')

    # Flujo
    estatus = models.CharField(max_length=20, choices=ESTATUS_CHOICES, default=EN_PROCESO, db_index=True)
    certificado = models.FileField(upload_to=ruta_certificado, storage=rpp_storage, blank=True, null=True)
    lote = models.ForeignKey('LoteRPP', null=True, blank=True, on_delete=models.PROTECT,
                             related_name='tramites')

    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_terminado = models.DateTimeField(blank=True, null=True)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name='+')
    history = HistoricalRecords()

    class Meta:
        ordering = ['-fecha_creacion']
        verbose_name = 'Trámite RPP'
        verbose_name_plural = 'Trámites RPP'

    def __str__(self):
        return f'RPP {self.folio_registral} · {self.nombre_cliente}'
