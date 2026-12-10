# rpp/serializers.py
from rest_framework import serializers

from .models import (ConfiguracionCorreoRPP, ParametrosFiscalesRPP, AfianzadoraRPP, CostoMunicipioRPP, EstadoRPP, MunicipioRPP, OficinaRPP,
                     LoteRPP, TiempoEntregaRPP, TipoTramiteRPP, TramiteRPP)
from .precios import calcular_precio, desglose_fiscal


class OficinaRPPSerializer(serializers.ModelSerializer):
    class Meta:
        model = OficinaRPP
        fields = ['id', 'afianzadora', 'nombre', 'activo']

    def validate_nombre(self, v):
        return ' '.join(v.split())


class AfianzadoraRPPSerializer(serializers.ModelSerializer):
    oficinas = OficinaRPPSerializer(many=True, read_only=True)

    class Meta:
        model = AfianzadoraRPP
        fields = ['id', 'nombre', 'maneja_oficinas', 'es_local', 'envia_correo', 'correo', 'nombre_persona',
                  'plantilla_asunto', 'plantilla_correo', 'activo', 'oficinas']

    def validate(self, attrs):
        inst = self.instance
        get = lambda k: attrs.get(k, getattr(inst, k, '' if k != 'envia_correo' else True))
        if get('envia_correo'):
            errores = {}
            if not (get('correo') or '').strip():
                errores['correo'] = 'El correo es obligatorio si la afianzadora recibe correos.'
            if not (get('nombre_persona') or '').strip():
                errores['nombre_persona'] = 'La persona es obligatoria si la afianzadora recibe correos.'
            if errores:
                raise serializers.ValidationError(errores)
        return attrs


class TiempoEntregaRPPSerializer(serializers.ModelSerializer):
    class Meta:
        model = TiempoEntregaRPP
        fields = ['id', 'tipo_tramite', 'nombre', 'dias', 'recargo', 'activo']


class MunicipioRPPSerializer(serializers.ModelSerializer):
    estado_nombre = serializers.CharField(source='estado.nombre', read_only=True)

    class Meta:
        model = MunicipioRPP
        fields = ['id', 'estado', 'estado_nombre', 'nombre']

    def validate_nombre(self, v):
        return ' '.join(v.split())


class EstadoRPPSerializer(serializers.ModelSerializer):
    municipios = MunicipioRPPSerializer(many=True, read_only=True)

    class Meta:
        model = EstadoRPP
        fields = ['id', 'nombre', 'activo', 'municipios']

    def validate_nombre(self, v):
        return ' '.join(v.split())


class CostoMunicipioRPPSerializer(serializers.ModelSerializer):
    municipio_nombre = serializers.CharField(source='municipio.nombre', read_only=True)
    estado = serializers.IntegerField(source='municipio.estado_id', read_only=True)
    estado_nombre = serializers.CharField(source='municipio.estado.nombre', read_only=True)

    class Meta:
        model = CostoMunicipioRPP
        fields = ['id', 'tipo_tramite', 'municipio', 'municipio_nombre', 'estado', 'estado_nombre', 'costo']


class TipoTramiteRPPSerializer(serializers.ModelSerializer):
    tiempos_entrega = TiempoEntregaRPPSerializer(many=True, read_only=True)
    costos_municipio = CostoMunicipioRPPSerializer(many=True, read_only=True)

    class Meta:
        model = TipoTramiteRPP
        fields = ['id', 'nombre', 'costo_base', 'activo', 'tiempos_entrega', 'costos_municipio']


class TramiteRPPSerializer(serializers.ModelSerializer):
    afianzadora_nombre = serializers.CharField(source='afianzadora.nombre', read_only=True)
    estado_nombre = serializers.CharField(source='estado.nombre', read_only=True)
    municipio_nombre = serializers.CharField(source='municipio.nombre', read_only=True)
    oficina_nombre = serializers.SerializerMethodField()
    tipo_tramite_nombre = serializers.CharField(source='tipo_tramite.nombre', read_only=True)
    tiempo_entrega_nombre = serializers.CharField(source='tiempo_entrega.nombre', read_only=True)
    es_local = serializers.BooleanField(source='afianzadora.es_local', read_only=True)
    estatus_display = serializers.CharField(source='get_estatus_display', read_only=True)
    # Datos del lote (factura, comprobante y correo son del lote, no de cada trámite)
    envia_correo = serializers.BooleanField(source='afianzadora.envia_correo', read_only=True)
    lote_estatus = serializers.CharField(source='lote.estatus', read_only=True, allow_null=True, default=None)
    factura_pdf = serializers.FileField(source='lote.factura_pdf', read_only=True, allow_null=True)
    factura_xml = serializers.FileField(source='lote.factura_xml', read_only=True, allow_null=True)
    comprobante_pago = serializers.FileField(source='lote.comprobante_pago', read_only=True, allow_null=True)
    correo_enviado_a = serializers.CharField(source='lote.correo_enviado_a', read_only=True, allow_null=True)
    fecha_envio_correo = serializers.DateTimeField(source='lote.fecha_envio_correo', read_only=True, allow_null=True)
    error_envio = serializers.CharField(source='lote.error_envio', read_only=True, allow_null=True)

    class Meta:
        model = TramiteRPP
        fields = [
            'id', 'folio_registral', 'nombre_cliente', 'direccion', 'estado', 'municipio',
            'estado_nombre', 'municipio_nombre', 'afianzadora', 'afianzadora_nombre', 'es_local', 'oficina', 'oficina_nombre', 'documento',
            'tipo_tramite', 'tipo_tramite_nombre', 'tiempo_entrega', 'tiempo_entrega_nombre',
            'costo_tramite', 'recargo_entrega', 'total', 'costo_por_municipio',
            'iva', 'total_factura', 'retencion_isr', 'retencion_iva', 'neto', 'envia_correo',
            'estatus', 'estatus_display',
            'certificado', 'lote', 'lote_estatus',
            'factura_pdf', 'factura_xml', 'comprobante_pago',
            'correo_enviado_a', 'fecha_envio_correo', 'error_envio',
            'fecha_creacion', 'fecha_terminado',
        ]
        read_only_fields = [
            'costo_tramite', 'recargo_entrega', 'total', 'costo_por_municipio', 'estatus',
            'iva', 'total_factura', 'retencion_isr', 'retencion_iva', 'neto',
            'tasa_iva', 'tasa_ret_isr', 'tasa_ret_iva',
            'certificado', 'lote', 'fecha_creacion', 'fecha_terminado',
        ]

    def get_oficina_nombre(self, obj):
        return obj.oficina.nombre if obj.oficina_id else ''

    def validate(self, attrs):
        inst = self.instance
        afianzadora = attrs.get('afianzadora', getattr(inst, 'afianzadora', None))
        tipo = attrs.get('tipo_tramite', getattr(inst, 'tipo_tramite', None))
        tiempo = attrs.get('tiempo_entrega', getattr(inst, 'tiempo_entrega', None))
        estado = attrs.get('estado', getattr(inst, 'estado', None))
        municipio = attrs.get('municipio', getattr(inst, 'municipio', None))

        if inst is not None and (inst.estatus != TramiteRPP.EN_PROCESO or inst.lote_id):
            raise serializers.ValidationError('Solo se puede editar un trámite En proceso que no se ha enviado.')
        if estado and municipio and municipio.estado_id != estado.id:
            raise serializers.ValidationError({'municipio': 'El municipio no pertenece al estado elegido.'})
        if estado and not estado.activo:
            raise serializers.ValidationError({'estado': 'El estado está inactivo.'})
        if afianzadora and not afianzadora.activo:
            raise serializers.ValidationError({'afianzadora': 'La afianzadora está inactiva.'})
        if tipo and not tipo.activo:
            raise serializers.ValidationError({'tipo_tramite': 'El trámite está inactivo.'})
        if tiempo and tipo and tiempo.tipo_tramite_id != tipo.id:
            raise serializers.ValidationError(
                {'tiempo_entrega': 'El tiempo de entrega no pertenece al trámite elegido.'})
        if tiempo and not tiempo.activo:
            raise serializers.ValidationError({'tiempo_entrega': 'El tiempo de entrega está inactivo.'})

        if afianzadora:
            oficina = attrs.get('oficina', getattr(inst, 'oficina', None))
            if afianzadora.maneja_oficinas:
                if not oficina:
                    raise serializers.ValidationError({'oficina': 'Esta afianzadora requiere la oficina.'})
                if oficina.afianzadora_id != afianzadora.id:
                    raise serializers.ValidationError({'oficina': 'La oficina no pertenece a la afianzadora elegida.'})
                if not oficina.activo:
                    raise serializers.ValidationError({'oficina': 'La oficina está inactiva.'})
            else:
                attrs['oficina'] = None
        return attrs

    def _aplicar_precio(self, validated):
        inst = self.instance
        precio = calcular_precio(
            validated.get('tipo_tramite', getattr(inst, 'tipo_tramite', None)),
            validated.get('tiempo_entrega', getattr(inst, 'tiempo_entrega', None)),
            validated.get('municipio', getattr(inst, 'municipio', None)),
        )
        validated.update(precio)

    def create(self, validated_data):
        self._aplicar_precio(validated_data)
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            validated_data['creado_por'] = request.user
        return super().create(validated_data)

    def update(self, instance, validated_data):
        self._aplicar_precio(validated_data)
        return super().update(instance, validated_data)


class TramiteEnLoteSerializer(serializers.ModelSerializer):
    tipo_tramite_nombre = serializers.CharField(source='tipo_tramite.nombre', read_only=True)

    class Meta:
        model = TramiteRPP
        fields = ['id', 'folio_registral', 'nombre_cliente', 'tipo_tramite_nombre', 'total', 'neto', 'certificado', 'estatus']


class LoteRPPSerializer(serializers.ModelSerializer):
    afianzadora_nombre = serializers.CharField(source='afianzadora.nombre', read_only=True)
    es_local = serializers.BooleanField(source='afianzadora.es_local', read_only=True)
    estatus_display = serializers.CharField(source='get_estatus_display', read_only=True)
    tramites = TramiteEnLoteSerializer(many=True, read_only=True)
    envia_correo = serializers.BooleanField(source='afianzadora.envia_correo', read_only=True)
    total = serializers.SerializerMethodField()      # bruto (subtotal) del lote
    desglose = serializers.SerializerMethodField()   # IVA, retenciones y neto sobre el subtotal del lote

    class Meta:
        model = LoteRPP
        fields = ['id', 'afianzadora', 'afianzadora_nombre', 'es_local', 'envia_correo', 'estatus', 'estatus_display',
                  'factura_pdf', 'factura_xml', 'comprobante_pago', 'correo_factura',
                  'correo_enviado_a', 'fecha_envio_correo', 'error_envio',
                  'fecha_creacion', 'fecha_terminado', 'tramites', 'total', 'desglose']
        read_only_fields = fields

    def get_total(self, obj):
        return str(sum((t.total for t in obj.tramites.all()), 0))

    def get_desglose(self, obj):
        # La factura es UNA por lote: el desglose se calcula sobre la suma, como en el Excel
        d = desglose_fiscal(sum((t.total for t in obj.tramites.all()), 0),
                            (obj.tasa_iva, obj.tasa_ret_isr, obj.tasa_ret_iva))
        return {k: str(v) for k, v in d.items()}


class ParametrosFiscalesRPPSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParametrosFiscalesRPP
        fields = ['tasa_iva', 'retencion_isr', 'retencion_iva']

    def validate(self, attrs):
        for campo, tope in (('tasa_iva', 1), ('retencion_isr', 1), ('retencion_iva', 1)):
            v = attrs.get(campo)
            if v is not None and not (0 <= v <= tope):
                raise serializers.ValidationError({campo: 'Debe estar entre 0 y 1 (por ejemplo 0.16 = 16 %).'})
        return attrs


class ConfiguracionCorreoRPPSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConfiguracionCorreoRPP
        fields = ['remitente_nombre', 'remitente_correo', 'reply_to', 'bcc', 'firma_html']

    def validate_firma_html(self, v):
        bajo = v.lower()
        if '<script' in bajo or '<iframe' in bajo or 'javascript:' in bajo or ' onerror=' in bajo or ' onload=' in bajo:
            raise serializers.ValidationError('La firma no puede incluir scripts, iframes ni eventos (onload, onerror…).')
        if len(v) > 20000:
            raise serializers.ValidationError('La firma es demasiado larga (máximo 20,000 caracteres).')
        return v
