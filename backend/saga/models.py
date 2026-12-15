import secrets
from django.db import models
from decimal import Decimal
from django.db import transaction
from django.core.validators import MinValueValidator, MaxValueValidator
from simple_history.models import HistoricalRecords


class Movimiento(models.Model):
    nombre = models.CharField(max_length=255, unique=True, verbose_name='Nombre del Movimiento')
    history = HistoricalRecords()

    class Meta:
        db_table = 'movimientos'
        verbose_name = 'Movimiento'
        verbose_name_plural = 'Movimientos'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre
    


class Estatus(models.Model):
    nombre = models.CharField(max_length=255, unique=True, verbose_name='Estatus del tramite')
    history = HistoricalRecords()
    class Meta:
        db_table = 'estatus'
        verbose_name = 'Estatus'
        verbose_name_plural = 'Estatus'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


class RamoFianza(models.Model):
    """Ramo principal de la fianza (ej. Administrativas, Crédito, Fidelidad, Judiciales)"""
    nombre = models.CharField(max_length=100, unique=True, verbose_name='Nombre del Ramo')
    history = HistoricalRecords()
    class Meta:
        db_table = 'ramos_fianza'
        verbose_name = 'Ramo de Fianza'
        verbose_name_plural = 'Ramos de Fianza'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


class TipoFianza(models.Model):
    """Sub-ramo / Tipo de fianza (ej. Obra Anticipo, Penal Amparo, etc.)"""
    ramo = models.ForeignKey(
        RamoFianza,
        on_delete=models.PROTECT,
        related_name='tipos',
        verbose_name='Ramo'
    )
    nombre = models.CharField(max_length=150, verbose_name='Nombre del Tipo')

    class Meta:
        db_table = 'tipos_fianza'
        verbose_name = 'Tipo de Fianza'
        verbose_name_plural = 'Tipos de Fianza'
        ordering = ['ramo__nombre', 'nombre']
        unique_together = [['ramo', 'nombre']]

    def __str__(self):
        return f"{self.ramo.nombre} – {self.nombre}"


class Tarea(models.Model):
    movimiento = models.ForeignKey(
        Movimiento,
        on_delete=models.CASCADE,
        related_name='tareas',
        verbose_name='Movimiento'
    )
    nombre = models.CharField(max_length=255, verbose_name='Nombre de la Tarea')
    bloqueado = models.BooleanField(default=False, verbose_name='Bloqueado')

    class Meta:
        db_table = 'tareas'
        verbose_name = 'Tarea'
        verbose_name_plural = 'Tareas'
        ordering = ['movimiento', 'nombre']

    def __str__(self):
        return f"{self.movimiento.nombre} - {self.nombre}"


class AfianzadoraLegacy(models.Model):
    id_afi = models.IntegerField(primary_key=True)
    nombre_afi = models.CharField(max_length=255)
    meta = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    afianzadora = models.IntegerField(default=1)

    class Meta:
        managed = False
        db_table = 'afianzadoras'
        verbose_name = 'Afianzadora Legacy'

    def __str__(self):
        return self.nombre_afi


class Tramite(models.Model):
    ESTATUS_PAGO_CHOICES = [
        ('SE MANDÓ RECIBO', 'SE MANDÓ RECIBO'),
        ('NO PAGADA', 'NO PAGADA'),
        ('PAGADA', 'PAGADA'),
        ('PENDIENTE', 'PENDIENTE'),
        ('NO APLICA', 'NO APLICA'),
    ]

    # Campos básicos
    folio = models.CharField(max_length=10, unique=True, blank=True, verbose_name='Folio')
    fecha = models.DateField(verbose_name='Fecha')
    creado_por = models.CharField(null=True, max_length=100, blank=True, verbose_name='Creado Por')

    # Cliente
    cliente_id = models.IntegerField(null=True, blank=True, verbose_name='ID Cliente')
    cliente_nombre = models.CharField(max_length=255, null=True, blank=True, verbose_name='Nombre del Cliente')

    # Agente
    agente_id = models.IntegerField(null=True, blank=True, verbose_name='ID Agente')
    agente_nombre = models.CharField(null=True, max_length=255, blank=True, verbose_name='Nombre del Agente')

    # Beneficiario
    beneficiario_id = models.IntegerField(null=True, blank=True, verbose_name='ID Beneficiario')
    beneficiario_nombre = models.CharField(null=True, max_length=255, blank=True, verbose_name='Nombre del Beneficiario')

    # Afianzadora
    afianzadora_id = models.IntegerField(null=True, blank=True, verbose_name='ID Afianzadora')
    afianzadora_nombre = models.CharField(null=True, max_length=255, blank=True, verbose_name='Nombre de la Afianzadora')

    # Movimiento
    movimiento = models.ForeignKey(
        Movimiento,
        on_delete=models.PROTECT,
        related_name='tramites',
        null=True,
        blank=True,
        verbose_name='Movimiento'
    )

    estatus = models.ForeignKey(
        Estatus,
        on_delete=models.PROTECT,
        related_name='tramites',
        null=True,
        blank=True,
        verbose_name='Estatus'
    )

    # ── NUEVOS CAMPOS ─────────────────────────────────────────────────────────
    tipo_fianza = models.ForeignKey(
        TipoFianza,
        on_delete=models.SET_NULL,
        related_name='tramites',
        null=True,
        blank=True,
        verbose_name='Tipo de Fianza'
    )
    relativo_a = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        verbose_name='Relativo A'
    )
    # ─────────────────────────────────────────────────────────────────────────

    # Información del proceso
    tipo_proceso = models.CharField(null=True, max_length=50, blank=True, verbose_name='Tipo de Proceso')
    programa_proveedores = models.BooleanField(null=True, default=False, verbose_name='Programa de Proveedores')
    numero_fianza = models.CharField(null=True, max_length=50, blank=True, verbose_name='Número de Fianza')

    # Información financiera
    prima_inicial = models.DecimalField(null=True, max_digits=15, decimal_places=2, default=Decimal('0.00'), verbose_name='Prima Inicial')
    prima_futura = models.DecimalField(null=True, max_digits=15, decimal_places=2, default=Decimal('0.00'), verbose_name='Prima Futura')
    prima_total = models.DecimalField(null=True, max_digits=15, decimal_places=2, default=Decimal('0.00'), verbose_name='Prima Total')
    importe_total = models.DecimalField(null=True, max_digits=15, decimal_places=2, default=Decimal('0.00'), verbose_name='Importe Total')

    fecha_termino = models.DateField(null=True, blank=True, verbose_name='Fecha de Término')
    fecha_emision = models.DateField(null=True, blank=True, verbose_name='Fecha de Emisión')

    # Información de pago
    fecha_pago = models.DateField(null=True, blank=True, verbose_name='Fecha de Pago')
    estatus_pago = models.CharField(
        null=True, max_length=50, choices=ESTATUS_PAGO_CHOICES,
        default='PENDIENTE', verbose_name='Estatus de Pago'
    )
    observaciones_pago = models.CharField(null=True, max_length=255, blank=True, verbose_name='Observaciones de Pago')

    # Timestamps
    fecha_creacion = models.DateTimeField(null=True, blank=True, auto_now_add=True, verbose_name='Fecha de Creación')
    fecha_actualizacion = models.DateTimeField(null=True, auto_now=True, verbose_name='Fecha de Actualización')
    history = HistoricalRecords()
    class Meta:
        db_table = 'tramites'
        verbose_name = 'Trámite'
        verbose_name_plural = 'Trámites'
        ordering = ['-fecha_creacion']
        indexes = [
            models.Index(fields=['folio']),
            models.Index(fields=['cliente_id']),
            models.Index(fields=['estatus']),
            models.Index(fields=['fecha']),
        ]

    def __str__(self):
        return f"{self.folio} - {self.cliente_nombre}"

    @staticmethod
    def generar_folio(usuario_inicial):
        inicial = usuario_inicial.upper()
        with transaction.atomic():
            folios_existentes = Tramite.objects.select_for_update().filter(
                folio__startswith=f"{inicial}-"
            ).values_list('folio', flat=True)

            if folios_existentes:
                numeros = []
                for folio in folios_existentes:
                    try:
                        numero = int(folio.split('-')[1])
                        numeros.append(numero)
                    except (IndexError, ValueError):
                        continue
                ultimo_numero = max(numeros) if numeros else 0
            else:
                ultimo_numero = 0

            nuevo_numero = ultimo_numero + 1
            return f"{inicial}-{nuevo_numero:04d}"

    def save(self, *args, **kwargs):
        if not self.folio and self.creado_por:
            inicial = self.creado_por[0].upper()
            self.folio = self.generar_folio(inicial)

        if self.prima_inicial is not None and self.prima_futura is not None:
            self.prima_total = self.prima_inicial + self.prima_futura

        super().save(*args, **kwargs)


class TramiteTarea(models.Model):
    tramite = models.ForeignKey(Tramite, on_delete=models.CASCADE, related_name='tramite_tareas', verbose_name='Trámite')
    tarea = models.ForeignKey(Tarea, on_delete=models.PROTECT, related_name='tramite_tareas', verbose_name='Tarea')
    completado = models.BooleanField(default=False, verbose_name='Completado')
    fecha_completado = models.DateField(null=True, blank=True, verbose_name='Fecha de Completado')
    observaciones = models.TextField(blank=True, verbose_name='Observaciones')

    class Meta:
        db_table = 'tramite_tareas'
        verbose_name = 'Tarea del Trámite'
        verbose_name_plural = 'Tareas del Trámite'
        unique_together = [['tramite', 'tarea']]
        ordering = ['tramite', 'tarea']

    def __str__(self):
        return f"{self.tramite.folio} - {self.tarea.nombre}"


class Compromiso(models.Model):
    CATEGORIA_CHOICES = [
        ('BC-AFIANZADORA', 'BC-AFIANZADORA'),
        ('CLIENTES-AFIANZADORA', 'CLIENTES-AFIANZADORA'),
        ('CLIENTES-BC', 'CLIENTES-BC'),
    ]
    TIPO_DOCUMENTOS = "DOCUMENTOS"
    TIPO_PAGO = "PAGO"
    TIPOS = [
        (TIPO_DOCUMENTOS, "Por documentos"),
        (TIPO_PAGO, "Compromiso de pago"),
    ]
    ACEPTACION_ESTADOS = [
        ("", "No solicitada"),
        ("PENDIENTE", "Pendiente de aceptación"),
        ("ACEPTADO", "Aceptado por el cliente"),
    ]

    email_cliente = models.EmailField(blank=True, default="")
    aceptacion_estado = models.CharField(max_length=10, choices=ACEPTACION_ESTADOS, blank=True, default="")
    token_aceptacion = models.CharField(max_length=64, unique=True, null=True, blank=True, editable=False)
    fecha_envio_aceptacion = models.DateTimeField(null=True, blank=True)
    fecha_aceptacion = models.DateTimeField(null=True, blank=True)
    ip_aceptacion = models.GenericIPAddressField(null=True, blank=True)
    tramite = models.ForeignKey(Tramite, on_delete=models.CASCADE, related_name='compromisos', verbose_name='Trámite')
    nombre_persona = models.CharField(max_length=255, verbose_name='Nombre de la Persona')
    categoria = models.CharField(max_length=50, choices=CATEGORIA_CHOICES, verbose_name='Categoría', blank=True, default="")
    tipo_compromiso = models.CharField(max_length=50, choices=TIPOS, verbose_name='Tipo', blank=True, default="")
    observaciones = models.TextField(blank=True, verbose_name='Observaciones')
    fecha_vencimiento = models.DateField(verbose_name='Fecha de Vencimiento')
    fecha_completado = models.DateField(null=True, blank=True, verbose_name='Fecha de Completado')
    completado = models.BooleanField(default=False, verbose_name='Completado')
    creado_por = models.CharField(max_length=255, verbose_name='Creado Por')
    completado_por = models.CharField(max_length=255, blank=True, verbose_name='Completado Por')
    fecha_creacion = models.DateTimeField(auto_now_add=True, verbose_name='Fecha de Creación')
    fecha_actualizacion = models.DateTimeField(auto_now=True, verbose_name='Fecha de Actualización')
    history = HistoricalRecords(excluded_fields=["token_aceptacion"])
    class Meta:
        db_table = 'compromisos'
        verbose_name = 'Compromiso'
        verbose_name_plural = 'Compromisos'
        ordering = ['fecha_vencimiento', '-completado']
        indexes = [
            models.Index(fields=['tramite', 'completado']),
            models.Index(fields=['fecha_vencimiento']),
        ]

    def __str__(self):
        return f"{self.tramite.folio} - {self.nombre_persona} ({self.categoria})"

    @property
    def esta_vencido(self):
        from django.utils import timezone
        if not self.completado and self.fecha_vencimiento:
            return self.fecha_vencimiento < timezone.now().date()
        return False


class ObservacionTramite(models.Model):
    tramite = models.ForeignKey(Tramite, on_delete=models.CASCADE, related_name='observaciones', verbose_name='Trámite')
    observacion = models.TextField(verbose_name='Observación')
    fecha = models.DateTimeField(verbose_name='Fecha')
    nombre = models.CharField(max_length=50, verbose_name='Nombre')
    history = HistoricalRecords()
    class Meta:
        db_table = 'observaciones_tramites'
        verbose_name = 'Observación del Trámite'
        verbose_name_plural = 'Observaciones de Trámites'
        ordering = ['-fecha']

    def __str__(self):
        return f"{self.tramite.folio} - {self.fecha} - {self.nombre}"

class MetaConversion(models.Model):
    """
    Meta de conversión de una afianzadora para un año.
    NO es la meta general (esa vive en la BD legacy: afianzadoras.meta).
    """
    # id_afi de la BD legacy. Sin FK porque esa BD no se maneja con el ORM.
    afianzadora_id = models.IntegerField(verbose_name='ID Afianzadora (legacy)')
    afianzadora_nombre = models.CharField(max_length=255, blank=True, verbose_name='Nombre de la Afianzadora')
    anio = models.PositiveSmallIntegerField(verbose_name='Año')
    meta_conversion = models.DecimalField(
        max_digits=15, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
        verbose_name='Meta de Conversión'
    )
    creado_por = models.CharField(max_length=150, blank=True, verbose_name='Creado Por')
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()
    class Meta:
        db_table = 'metas_conversion'
        verbose_name = 'Meta de Conversión'
        verbose_name_plural = 'Metas de Conversión'
        ordering = ['-anio', 'afianzadora_nombre']
        constraints = [
            models.UniqueConstraint(
                fields=['afianzadora_id', 'anio'],
                name='uniq_meta_conversion_afianzadora_anio'
            )
        ]
 
    def __str__(self):
        return f"{self.afianzadora_nombre or self.afianzadora_id} - {self.anio}"
 
 
class MetaConversionRamo(models.Model):
    """Ramo que cuenta para una meta y el % de su prima que se toma en cuenta."""
    meta = models.ForeignKey(MetaConversion, on_delete=models.CASCADE, related_name='ramos')
    ramo = models.ForeignKey(RamoFianza, on_delete=models.PROTECT, related_name='metas_conversion')
    porcentaje = models.DecimalField(
        max_digits=5, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01')), MaxValueValidator(Decimal('100'))],
        verbose_name='% que se toma en cuenta'
    )
    history = HistoricalRecords()
    class Meta:
        db_table = 'metas_conversion_ramos'
        verbose_name = 'Ramo de Meta de Conversión'
        verbose_name_plural = 'Ramos de Metas de Conversión'
        ordering = ['ramo__nombre']
        constraints = [
            models.UniqueConstraint(fields=['meta', 'ramo'], name='uniq_meta_ramo')
        ]
 
    def __str__(self):
        return f"{self.meta} / {self.ramo.nombre} ({self.porcentaje}%)"
    
class GastoExpedicion(models.Model):
    """
    Catálogo: gasto de expedición de una afianzadora y el % de comisión que se gana sobre él.
    Ej.: Liberty -> $2,500 de gasto de expedición -> 50% de comisión.
    """
    afianzadora_id = models.IntegerField(unique=True, verbose_name='ID Afianzadora (legacy)')
    afianzadora_nombre = models.CharField(max_length=255, blank=True, verbose_name='Nombre de la Afianzadora')
    monto = models.DecimalField(
        max_digits=15, decimal_places=2,
        validators=[MinValueValidator(Decimal('0'))],
        verbose_name='Gasto de expedición (por trámite)'
    )
    porcentaje_comision = models.DecimalField(
        max_digits=5, decimal_places=2,
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
        verbose_name='% de comisión sobre el gasto de expedición'
    )
    creado_por = models.CharField(max_length=150, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()
    class Meta:
        db_table = 'gastos_expedicion'
        verbose_name = 'Gasto de Expedición'
        verbose_name_plural = 'Gastos de Expedición'
        ordering = ['afianzadora_nombre']
 
    def __str__(self):
        return f"{self.afianzadora_nombre or self.afianzadora_id}: ${self.monto} ({self.porcentaje_comision}%)"
 
 
class ComisionRamo(models.Model):
    """Parametrización de comisiones de un ramo para una afianzadora."""
    afianzadora_id = models.IntegerField(verbose_name='ID Afianzadora (legacy)')
    afianzadora_nombre = models.CharField(max_length=255, blank=True)
    ramo = models.ForeignKey(RamoFianza, on_delete=models.PROTECT, related_name='comisiones')
    creado_por = models.CharField(max_length=150, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
 
    class Meta:
        db_table = 'comisiones_ramo'
        verbose_name = 'Comisión por Ramo'
        verbose_name_plural = 'Comisiones por Ramo'
        ordering = ['afianzadora_nombre', 'ramo__nombre']
        constraints = [
            models.UniqueConstraint(fields=['afianzadora_id', 'ramo'], name='uniq_comision_afianzadora_ramo')
        ]
 
    def __str__(self):
        return f"{self.afianzadora_nombre or self.afianzadora_id} / {self.ramo.nombre}"
 
 
class ComisionMovimiento(models.Model):
    """Comisión de un movimiento dentro de un ramo, con pronto pago opcional."""
    comision_ramo = models.ForeignKey(ComisionRamo, on_delete=models.CASCADE, related_name='movimientos')
    movimiento = models.ForeignKey(Movimiento, on_delete=models.PROTECT, related_name='comisiones')
    porcentaje_comision = models.DecimalField(
        max_digits=5, decimal_places=2,
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
        verbose_name='% de comisión sobre la prima total'
    )
    # Algunos movimientos (p. ej. una cancelación) no cobran gasto de expedición
    aplica_gasto_expedicion = models.BooleanField(default=True, verbose_name='Aplica gasto de expedición')
    pronto_pago = models.BooleanField(default=False)
    porcentaje_pronto_pago = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
        verbose_name='% de comisión por pronto pago'
    )
    # Trámites del programa de proveedores (agente RBG-PP): % que se le RESTA a la comisión ya calculada.
    # Ej.: comisión 35% y descuento 70% -> sobre 2,600: 910 - 70% = 273. Vacío = esos trámites no entran al reporte.
    descuento_programa_proveedores = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
        verbose_name='% que se descuenta de la comisión en programa de proveedores'
    )
 
    class Meta:
        db_table = 'comisiones_movimiento'
        verbose_name = 'Comisión por Movimiento'
        verbose_name_plural = 'Comisiones por Movimiento'
        ordering = ['movimiento__nombre']
        constraints = [
            models.UniqueConstraint(fields=['comision_ramo', 'movimiento'], name='uniq_comision_ramo_movimiento')
        ]
 
    def __str__(self):
        return f"{self.comision_ramo} / {self.movimiento.nombre} ({self.porcentaje_comision}%)"

class MetaConversionTipo(models.Model):
    """Subramo (tipo de fianza) que cuenta para una meta y el % de su prima que se toma en cuenta."""
    meta = models.ForeignKey(MetaConversion, on_delete=models.CASCADE, related_name='tipos')
    tipo_fianza = models.ForeignKey(TipoFianza, on_delete=models.PROTECT, related_name='metas_conversion')
    porcentaje = models.DecimalField(
        max_digits=5, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01')), MaxValueValidator(Decimal('100'))],
        verbose_name='% que se toma en cuenta'
    )
    history = HistoricalRecords()
    class Meta:
        db_table = 'metas_conversion_tipos'
        verbose_name = 'Subramo de Meta de Conversión'
        verbose_name_plural = 'Subramos de Metas de Conversión'
        ordering = ['tipo_fianza__ramo__nombre', 'tipo_fianza__nombre']
        constraints = [
            models.UniqueConstraint(fields=['meta', 'tipo_fianza'], name='uniq_meta_tipo_fianza')
        ]
 
    def __str__(self):
        return f"{self.meta} / {self.tipo_fianza} ({self.porcentaje}%)"
    
class MetaConversionMes(models.Model):
    """
    Mes en que las ventas cuentan multiplicadas para el AVANCE de la meta (por ejemplo ×2).
    Los meses que no aparecen aquí cuentan ×1. No cambia las cifras reales de venta: solo pondera la prima de ese mes
    (por fecha de término) dentro del avance de la meta.
    """
    meta = models.ForeignKey(MetaConversion, on_delete=models.CASCADE, related_name='meses')
    mes = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(12)], verbose_name='Mes (1-12)'
    )
    factor = models.DecimalField(
        max_digits=4, decimal_places=2, default=Decimal('2'),
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('10'))],
        verbose_name='Multiplicador'
    )

    class Meta:
        db_table = 'metas_conversion_meses'
        verbose_name = 'Mes con multiplicador de Meta de Conversión'
        verbose_name_plural = 'Meses con multiplicador de Metas de Conversión'
        ordering = ['mes']
        constraints = [
            models.UniqueConstraint(fields=['meta', 'mes'], name='uniq_meta_mes')
        ]

    def __str__(self):
        return f"{self.meta} / mes {self.mes} ×{self.factor}"