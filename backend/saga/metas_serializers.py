# saga/metas_serializers.py
import logging

from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import APIException

from .legacy_helpers import get_afianzadora_by_id
from .models import MetaConversion, MetaConversionMes, MetaConversionTipo

logger = logging.getLogger(__name__)


class LegacyNoDisponible(APIException):
    status_code = 503
    default_detail = 'No se pudo consultar la base de datos de afianzadoras. Intenta de nuevo en unos minutos.'
    default_code = 'legacy_no_disponible'


class MetaConversionTipoSerializer(serializers.ModelSerializer):
    tipo_nombre = serializers.CharField(source='tipo_fianza.nombre', read_only=True)
    ramo_id = serializers.IntegerField(source='tipo_fianza.ramo_id', read_only=True)
    ramo_nombre = serializers.CharField(source='tipo_fianza.ramo.nombre', read_only=True)

    class Meta:
        model = MetaConversionTipo
        fields = ['id', 'tipo_fianza', 'tipo_nombre', 'ramo_id', 'ramo_nombre', 'porcentaje']


class MetaConversionMesSerializer(serializers.ModelSerializer):
    class Meta:
        model = MetaConversionMes
        fields = ['mes', 'factor']


class MetaConversionSerializer(serializers.ModelSerializer):
    """
    Se guarda todo de una vez (meta + subramos con su % + meses con multiplicador).
    Los subramos son los tipos de fianza:

    {
      "afianzadora_id": 1, "anio": 2026, "meta_conversion": "6000000",
      "tipos": [{"tipo_fianza": 12, "porcentaje": "100"}, {"tipo_fianza": 15, "porcentaje": "20"}],
      "meses": [{"mes": 3, "factor": "2"}, {"mes": 4, "factor": "2"}]
    }

    En PUT/PATCH la lista de subramos REEMPLAZA a la anterior. Lo mismo la de meses, pero solo si viene: sin `meses`
    se conservan los que ya tenía la meta (así un cliente que no los conoce no los borra).
    Los meses que no aparecen cuentan ×1.
    """
    tipos = MetaConversionTipoSerializer(many=True, allow_empty=False)
    meses = MetaConversionMesSerializer(many=True, required=False)

    class Meta:
        model = MetaConversion
        fields = [
            'id', 'afianzadora_id', 'afianzadora_nombre', 'anio',
            'meta_conversion', 'tipos', 'meses',
            'creado_por', 'fecha_creacion', 'fecha_actualizacion',
        ]
        read_only_fields = ['afianzadora_nombre', 'creado_por', 'fecha_creacion', 'fecha_actualizacion']

    def validate_anio(self, value):
        if not 2000 <= value <= 2100:
            raise serializers.ValidationError('Año fuera de rango.')
        if self.instance is not None and value != self.instance.anio:
            raise serializers.ValidationError('No se puede cambiar el año de una meta existente.')
        return value

    def validate_afianzadora_id(self, value):
        if self.instance is not None:
            if value != self.instance.afianzadora_id:
                raise serializers.ValidationError('No se puede cambiar la afianzadora de una meta existente.')
            return value

        try:
            afi = get_afianzadora_by_id(value)
        except Exception:
            logger.exception('Error consultando afianzadora %s en la BD legacy', value)
            raise LegacyNoDisponible()

        if not afi:
            raise serializers.ValidationError('La afianzadora no existe o está eliminada en la BD legacy.')

        self._afianzadora_legacy = afi
        return value

    def validate_tipos(self, value):
        ids = [t['tipo_fianza'].id for t in value]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError('Hay subramos repetidos.')
        return value

    def validate_meses(self, value):
        numeros = [m['mes'] for m in value]
        if len(numeros) != len(set(numeros)):
            raise serializers.ValidationError('Hay meses repetidos.')
        return value

    @transaction.atomic
    def create(self, validated_data):
        tipos = validated_data.pop('tipos')
        meses = validated_data.pop('meses', [])
        validated_data['afianzadora_nombre'] = self._afianzadora_legacy.get('nombre') or ''
        meta = MetaConversion.objects.create(**validated_data)
        MetaConversionTipo.objects.bulk_create(
            [MetaConversionTipo(meta=meta, **t) for t in tipos]
        )
        MetaConversionMes.objects.bulk_create(
            [MetaConversionMes(meta=meta, **m) for m in meses]
        )
        return meta

    @transaction.atomic
    def update(self, instance, validated_data):
        tipos = validated_data.pop('tipos', None)
        meses = validated_data.pop('meses', None)
        if 'meta_conversion' in validated_data:
            instance.meta_conversion = validated_data['meta_conversion']
        instance.save()

        if tipos is not None:
            instance.tipos.all().delete()
            MetaConversionTipo.objects.bulk_create(
                [MetaConversionTipo(meta=instance, **t) for t in tipos]
            )
        if meses is not None:
            instance.meses.all().delete()
            MetaConversionMes.objects.bulk_create(
                [MetaConversionMes(meta=instance, **m) for m in meses]
            )
        return instance