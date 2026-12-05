from django.db import models
from django.contrib.auth import get_user_model
from django.db.models import JSONField

User = get_user_model()

class SupportCategory(models.Model):
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    isActive = models.BooleanField(default=True)
    
    defaultTech = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='category_default_tech')
    parent = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='children')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = 'helpdesk'

class SupportTicket(models.Model):
    STATUS_CHOICES = [
        ('ABIERTO', 'Abierto'),
        ('EN_PROGRESO', 'En Progreso'),
        ('ESPERANDO_USUARIO', 'Esperando Usuario'),
        ('RESUELTO', 'Resuelto'),
        ('CERRADO', 'Cerrado'),
    ]
    PRIORITY_CHOICES = [('BAJA', 'Baja'), ('MEDIA', 'Media'), ('ALTA', 'Alta'), ('URGENTE', 'Urgente')]

    folio = models.AutoField(primary_key=True) # Autoincremental tipo int
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=50, choices=STATUS_CHOICES, default='ABIERTO')
    priority = models.CharField(max_length=50, choices=PRIORITY_CHOICES, default='MEDIA')
    caseType = models.CharField(max_length=100, default='INCIDENTE')
    source = models.CharField(max_length=100, default='PORTAL')

    creator = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_support_tickets')
    category = models.ForeignKey(SupportCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='tickets')
    assignedTech = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_support_tickets')

    firstResponseAt = models.DateTimeField(null=True, blank=True)
    resolvedAt = models.DateTimeField(null=True, blank=True)
    closedAt = models.DateTimeField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = 'helpdesk'

class SupportComment(models.Model):
    text = models.TextField()
    supportTicket = models.ForeignKey(SupportTicket, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='support_comments')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = 'helpdesk'
        ordering = ['created_at']

class SupportAttachment(models.Model):
    # En Django, FileField se encarga de subir a la nube (R2/S3) automáticamente si configuras django-storages
    file = models.FileField(upload_to='helpdesk_attachments/')
    fileName = models.CharField(max_length=255)
    fileType = models.CharField(max_length=100)
    
    supportTicket = models.ForeignKey(SupportTicket, on_delete=models.CASCADE, related_name='attachments', null=True, blank=True)
    supportComment = models.ForeignKey(SupportComment, on_delete=models.CASCADE, related_name='attachments', null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = 'helpdesk'

class SupportAuditLog(models.Model):
    supportTicket = models.ForeignKey(SupportTicket, on_delete=models.CASCADE, related_name='auditLogs')
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    action = models.CharField(max_length=255)
    details = JSONField(default=dict)
    timeElapsedSeconds = models.IntegerField(null=True, blank=True) # Segundos transcurridos
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = 'helpdesk'