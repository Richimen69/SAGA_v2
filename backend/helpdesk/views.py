from rest_framework import viewsets, status
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django.utils import timezone
from django.db import transaction
from django.db.models import Count
from datetime import timedelta

from .models import SupportCategory, SupportTicket, SupportComment, SupportAttachment, SupportAuditLog
from .serializers import SupportCategorySerializer, SupportTicketSerializer, SupportCommentSerializer
from rest_framework.permissions import IsAuthenticated
from django.contrib.auth import get_user_model


User = get_user_model()

class SupportCategoryViewSet(viewsets.ModelViewSet):
    queryset = SupportCategory.objects.all().order_by('name')
    serializer_class = SupportCategorySerializer

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_tech_users(request):
    # Aquí filtramos a los usuarios que son técnicos o admins.
    # NOTA: Ajusta el filtro "is_staff=True" si en tu modelo usas un campo "role='ADMIN'"
    techs = User.objects.filter(is_staff=True, is_active=True)
    
    # Devolvemos un JSON simple con id y name
    data = []
    for t in techs:
        # Usa 'username' o 'name' dependiendo de cómo se llame el campo en tu modelo User
        name_value = getattr(t, 'first_name', t.username) or t.username
        data.append({'id': t.id, 'name': name_value})
        
    return Response(data)

class SupportTicketViewSet(viewsets.ModelViewSet):
    queryset = SupportTicket.objects.all().order_by('-created_at')
    serializer_class = SupportTicketSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        # Filtra tickets según el rol del usuario (igual que tu lógica)
        user = self.request.user
        role = getattr(user, 'role', 'USER')
        if role == 'USER':
            return SupportTicket.objects.filter(creator=user).order_by('-created_at')
        return SupportTicket.objects.all().order_by('-created_at')

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        data = request.data
        category_id = data.get('categoryId')
        files = request.FILES.getlist('files')
        
        # --- LÓGICA DE CREADOR ---
        # Por defecto, el creador es quien hace la petición
        creator_user = request.user 
        
        # Si mandan un creatorId desde el frontend Y el usuario actual es Admin (is_staff)
        creator_id = data.get('creatorId')
        if creator_id and getattr(request.user, 'is_staff', False):
            # Buscamos al usuario seleccionado en el dropdown
            selected_user = User.objects.filter(id=creator_id).first()
            if selected_user:
                creator_user = selected_user

        # 2. Determinar técnico asignado por defecto
        assigned_tech = None
        category = SupportCategory.objects.filter(id=category_id).first()
        if category and category.defaultTech:
            assigned_tech = category.defaultTech

        # 3. Crear Ticket
        ticket = SupportTicket.objects.create(
            title=data.get('title'),
            description=data.get('description'),
            creator=creator_user, # <--- Usamos el usuario resuelto arriba
            category=category,
            caseType=data.get('caseType', 'INCIDENTE'),
            source=data.get('source', 'PORTAL'),
            assignedTech=assigned_tech,
            status='ABIERTO'
        )

        # 4. Guardar Archivos (Django los sube automáticamente a R2 vía FileField)
        for f in files:
            SupportAttachment.objects.create(
                supportTicket=ticket,
                file=f,
                fileName=f.name,
                fileType=f.content_type
            )

        # 5. Auditoría
        SupportAuditLog.objects.create(
            supportTicket=ticket,
            user=request.user,
            action='TICKET_CREATED',
            details={'status': 'ABIERTO', 'autoAssignedTo': assigned_tech.id if assigned_tech else None},
            timeElapsedSeconds=0
        )

        serializer = self.get_serializer(ticket)
        return Response({'success': True, 'data': serializer.data}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['patch'], url_path='status')
    @transaction.atomic
    def update_status(self, request, pk=None):
        ticket = self.get_object()
        new_status = request.data.get('newStatus')
        tech_id = request.data.get('techId')

        if not new_status:
            return Response({"error": "newStatus es requerido"}, status=status.HTTP_400_BAD_REQUEST)

        # 1. Calcular tiempo transcurrido desde el último log
        last_log = SupportAuditLog.objects.filter(supportTicket=ticket).order_by('-created_at').first()
        time_elapsed = 0
        if last_log:
            time_elapsed = int((timezone.now() - last_log.created_at).total_seconds())

        old_status = ticket.status

        # 2. Actualizar ticket
        ticket.status = new_status
        if tech_id:
            ticket.assignedTech_id = tech_id
        
        if new_status == 'RESUELTO' and old_status != 'RESUELTO':
            ticket.resolvedAt = timezone.now()
        elif new_status == 'CERRADO' and old_status != 'CERRADO':
            ticket.closedAt = timezone.now()
            
        ticket.save()

        # 3. Guardar Auditoría
        SupportAuditLog.objects.create(
            supportTicket=ticket,
            user=request.user,
            action='STATUS_CHANGE',
            details={'from': old_status, 'to': new_status},
            timeElapsedSeconds=time_elapsed
        )

        return Response({'success': True, 'data': self.get_serializer(ticket).data})


class SupportCommentViewSet(viewsets.ViewSet):
    parser_classes = [MultiPartParser, FormParser]

    @transaction.atomic
    def create(self, request):
        ticket_id = request.data.get('ticketId')
        text = request.data.get('text')
        files = request.FILES.getlist('files')

        ticket = SupportTicket.objects.filter(folio=ticket_id).first() # o pk=ticket_id dependiendo tu UI
        if not ticket:
            return Response({'error': 'Ticket no encontrado'}, status=status.HTTP_404_NOT_FOUND)

        # 1. Guardar Comentario
        comment = SupportComment.objects.create(
            text=text,
            supportTicket=ticket,
            author=request.user
        )

        # 2. Guardar adjuntos del comentario
        for f in files:
            SupportAttachment.objects.create(
                supportComment=comment,
                file=f,
                fileName=f.name,
                fileType=f.content_type
            )

        serializer = SupportCommentSerializer(comment)
        return Response({'success': True, 'data': serializer.data}, status=status.HTTP_201_CREATED)


class SupportMetricsViewSet(viewsets.ViewSet):
    @action(detail=False, methods=['get'])
    def metrics(self, request):
        # 1. KPIs Generales
        total = SupportTicket.objects.count()
        assigned = SupportTicket.objects.filter(assignedTech__isnull=False).count()
        closed = SupportTicket.objects.filter(status='CERRADO').count()
        pending = SupportTicket.objects.filter(status__in=['ABIERTO', 'ESPERANDO_USUARIO']).count()
        problems = SupportTicket.objects.filter(status='EN_PROGRESO').count()

        # 2. Principales Categorías (Top 5 usando ORM)
        top_categories = SupportTicket.objects.values('category__name') \
                            .annotate(count=Count('folio')) \
                            .order_by('-count')[:5]
        
        # 3. Fuentes de Solicitud (Top)
        top_sources = SupportTicket.objects.values('source') \
                            .annotate(count=Count('folio')) \
                            .order_by('-count')

        # 4. Solicitantes (Top 5)
        top_requesters = SupportTicket.objects.values('creator__username') \
                            .annotate(count=Count('folio')) \
                            .order_by('-count')[:5]

        # 5. Agrupación mensual (Para los últimos 6 meses en backend)
        # Nota: Puedes armar el array iterando meses tal como hacías en JS si tu base de datos (Postgres/MySQL)
        # tiene discrepancias con TruncMonth, pero el ORM base se encarga.

        return Response({
            'success': True,
            'data': {
                'kpis': {
                    'total': total,
                    'assigned': assigned,
                    'closed': closed,
                    'pending': pending,
                    'problems': problems
                },
                'topCategories': [{'name': c['category__name'] or 'Sin Categoría', 'count': c['count']} for c in top_categories],
                'topSources': [{'name': s['source'], 'count': s['count']} for s in top_sources],
                'topRequesters': [{'name': r['creator__username'], 'count': r['count']} for r in top_requesters]
            }
        })