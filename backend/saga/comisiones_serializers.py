# saga/comisiones_serializers.py
import logging

from django.db import transaction
from rest_framework import serializers

from .legacy_helpers import get_afianzadora_by_id
from .metas_serializers import LegacyNoDisponible
from .models import ComisionMovimiento, ComisionRamo, GastoExpedicion

logger = logging.getLogger(__name__)


def _afianzadora_legacy(afianzadora_id):
    """Valida que la afianzadora exista en la BD legacy y devuelve sus datos."""
    try:
        afi = get_afianzadora_by_id(afianzadora_id)
    except Exception:
        logger.exception('Error consultando afianzadora %s en la BD legacy', afianzadora_id)
        raise LegacyNoDisponible()
    if not afi:
        raise serializers.ValidationError('La afianzadora no existe o está eliminada en la BD legacy.')
    return afi


# ───────────────────────── catálogo: gastos de expedición ─────────────────────────
class GastoExpedicionSerializer(serializers.ModelSerializer):
    class Meta:
        model = GastoExpedicion
        fields = [
            'id', 'afianzadora_id', 'afianzadora_nombre', 'monto', 'porcentaje_comision',
            'creado_por', 'fecha_creacion', 'fecha_actualizacion',
        ]
        read_only_fields = ['afianzadora_nombre', 'creado_por', 'fecha_creacion', 'fecha_actualizacion']

    def validate_afianzadora_id(self, value):
        if self.instance is not None:
            if value != self.instance.afianzadora_id:
                raise serializers.ValidationError('No se puede cambiar la afianzadora de un gasto existente.')
            return value
        self._afianzadora_legacy = _afianzadora_legacy(value)
        return value

    def create(self, validated_data):
        validated_data['afianzadora_nombre'] = self._afianzadora_legacy.get('nombre') or ''
        return super().create(validated_data)


# ───────────────────────── parametrización de comisiones ─────────────────────────
class ComisionMovimientoSerializer(serializers.ModelSerializer):
    movimiento_nombre = serializers.CharField(source='movimiento.nombre', read_only=True)

    class Meta:
        model = ComisionMovimiento
        fields = [
            'id', 'movimiento', 'movimiento_nombre', 'porcentaje_comision',
            'aplica_gasto_expedicion', 'pronto_pago', 'porcentaje_pronto_pago',
            'descuento_programa_proveedores',
        ]

    def validate(self, attrs):
        if attrs.get('pronto_pago'):
            if attrs.get('porcentaje_pronto_pago') is None:
                raise serializers.ValidationError({'porcentaje_pronto_pago': 'Indica el % de comisión por pronto pago.'})
        else:
            attrs['pronto_pago'] = False
            attrs['porcentaje_pronto_pago'] = None   # sin pronto pago no se guarda un % huérfano
        return attrs


class ComisionRamoSerializer(serializers.ModelSerializer):
    """
    Se guarda todo de una vez (afianzadora + ramo + sus movimientos):
    {
      "afianzadora_id": 1, "ramo": 3,
      "movimientos": [{"movimiento": 21, "porcentaje_comision": "35", "pronto_pago": true, "porcentaje_pronto_pago": "2"}]
    }
    En PUT/PATCH la lista de movimientos REEMPLAZA a la anterior.
    `gasto_expedicion` es solo lectura: se toma del catálogo de Gastos de expedición.
    """
    ramo_nombre = serializers.CharField(source='ramo.nombre', read_only=True)
    movimientos = ComisionMovimientoSerializer(many=True, allow_empty=False)
    gasto_expedicion = serializers.SerializerMethodField()

    class Meta:
        model = ComisionRamo
        fields = [
            'id', 'afianzadora_id', 'afianzadora_nombre', 'ramo', 'ramo_nombre',
            'movimientos', 'gasto_expedicion', 'creado_por', 'fecha_creacion', 'fecha_actualizacion',
        ]
        read_only_fields = ['afianzadora_nombre', 'creado_por', 'fecha_creacion', 'fecha_actualizacion']

    def get_gasto_expedicion(self, obj):
        gastos = self.context.get('gastos')
        gasto = gastos.get(obj.afianzadora_id) if gastos is not None else (
            GastoExpedicion.objects.filter(afianzadora_id=obj.afianzadora_id).first()
        )
        if gasto is None:
            return None
        return {'monto': float(gasto.monto), 'porcentaje_comision': float(gasto.porcentaje_comision)}

    def validate_afianzadora_id(self, value):
        if self.instance is not None:
            if value != self.instance.afianzadora_id:
                raise serializers.ValidationError('No se puede cambiar la afianzadora de una parametrización existente.')
            return value
        self._afianzadora_legacy = _afianzadora_legacy(value)
        return value

    def validate_ramo(self, value):
        if self.instance is not None and value.id != self.instance.ramo_id:
            raise serializers.ValidationError('No se puede cambiar el ramo de una parametrización existente.')
        return value

    def validate_movimientos(self, value):
        ids = [m['movimiento'].id for m in value]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError('Hay movimientos repetidos.')
        return value

    @transaction.atomic
    def create(self, validated_data):
        movimientos = validated_data.pop('movimientos')
        validated_data['afianzadora_nombre'] = self._afianzadora_legacy.get('nombre') or ''
        comision = ComisionRamo.objects.create(**validated_data)
        ComisionMovimiento.objects.bulk_create(
            [ComisionMovimiento(comision_ramo=comision, **m) for m in movimientos]
        )
        return comision

    @transaction.atomic
    def update(self, instance, validated_data):
        movimientos = validated_data.pop('movimientos', None)
        instance.save()   # actualiza fecha_actualizacion
        if movimientos is not None:
            instance.movimientos.all().delete()
            ComisionMovimiento.objects.bulk_create(
                [ComisionMovimiento(comision_ramo=instance, **m) for m in movimientos]
            )
        return instance