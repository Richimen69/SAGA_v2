# saga/comisiones_views.py
import logging
from datetime import date

from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from .comisiones import a_json, reporte_comisiones
from .comisiones_serializers import ComisionRamoSerializer, GastoExpedicionSerializer
from .dashboard_fianzas import _parse_fecha
from .legacy_helpers import get_afianzadoras
from .metas_serializers import LegacyNoDisponible
from .models import ComisionRamo, GastoExpedicion

logger = logging.getLogger(__name__)

# Las comisiones son información financiera sensible: solo usuarios staff (lectura y escritura).
SOLO_STAFF = [IsAdminUser]


class GastoExpedicionViewSet(viewsets.ModelViewSet):
    """
    Catálogo de gastos de expedición, uno por afianzadora.

    GET /api/gastos-expedicion/afianzadoras/  -> afianzadoras de la BD legacy + su gasto configurado
    """
    queryset = GastoExpedicion.objects.all()
    serializer_class = GastoExpedicionSerializer
    permission_classes = SOLO_STAFF

    def perform_create(self, serializer):
        serializer.save(creado_por=self.request.user.get_username())

    @action(detail=False, methods=['get'])
    def afianzadoras(self, request):
        try:
            legacy = get_afianzadoras()
        except Exception:
            logger.exception('Error leyendo afianzadoras de la BD legacy')
            raise LegacyNoDisponible()

        gastos = {g.afianzadora_id: g for g in GastoExpedicion.objects.all()}
        data = []
        for afi in legacy:
            g = gastos.get(afi['id'])
            data.append({
                'id': afi['id'],
                'nombre': afi['nombre'],
                'configurada': g is not None,
                'gasto_id': g.id if g else None,
                'monto': float(g.monto) if g else None,
                'porcentaje_comision': float(g.porcentaje_comision) if g else None,
            })
        return Response({'afianzadoras': data})


class ComisionRamoViewSet(viewsets.ModelViewSet):
    """Parametrización de comisiones por afianzadora y ramo (con sus movimientos)."""
    queryset = ComisionRamo.objects.select_related('ramo').prefetch_related('movimientos__movimiento')
    serializer_class = ComisionRamoSerializer
    permission_classes = SOLO_STAFF
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['afianzadora_id', 'ramo']

    def get_serializer_context(self):
        contexto = super().get_serializer_context()
        contexto['gastos'] = {g.afianzadora_id: g for g in GastoExpedicion.objects.all()}
        return contexto

    def perform_create(self, serializer):
        serializer.save(creado_por=self.request.user.get_username())


class ReporteComisionesView(APIView):
    """
    GET /api/reportes/comisiones/?fecha_inicio=2026-01-01&fecha_fin=2026-03-31&afianzadora_id=1
    Sin fechas: el año en curso. Sin afianzadora_id: todas las que tienen parametrización.
    Con detalle=1 incluye `detalle`: una fila por trámite, con su comisión.
    """
    permission_classes = SOLO_STAFF

    def get(self, request):
        raw_inicio = request.query_params.get('fecha_inicio')
        raw_fin = request.query_params.get('fecha_fin')
        if bool(raw_inicio) != bool(raw_fin):
            raise ValidationError({'fecha_inicio': 'Indica fecha_inicio y fecha_fin juntas.'})
        if raw_inicio:
            desde, hasta = _parse_fecha(raw_inicio, 'fecha_inicio'), _parse_fecha(raw_fin, 'fecha_fin')
            if desde > hasta:
                raise ValidationError({'fecha_fin': 'La fecha final no puede ser anterior a la inicial.'})
        else:
            anio = timezone.localdate().year
            desde, hasta = date(anio, 1, 1), date(anio, 12, 31)

        afianzadora_id = None
        raw_afi = request.query_params.get('afianzadora_id')
        if raw_afi:
            try:
                afianzadora_id = int(raw_afi)
            except ValueError:
                raise ValidationError({'afianzadora_id': 'Debe ser un número entero.'})

        # detalle=1 agrega el listado trámite por trámite (lo usa el Excel)
        detalle = request.query_params.get('detalle', '').lower() in ('1', 'true', 'si', 'sí')
        return Response(a_json(reporte_comisiones(desde, hasta, afianzadora_id, detalle)))