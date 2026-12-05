from rest_framework import serializers
from .models import SupportCategory, SupportTicket, SupportComment, SupportAttachment, SupportAuditLog
from django.contrib.auth import get_user_model

User = get_user_model()

class UserMinSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username'] # Cambia 'username' por 'name' si ese es tu campo real en Django

class SupportAttachmentSerializer(serializers.ModelSerializer):
    fileUrl = serializers.FileField(source='file', read_only=True)

    class Meta:
        model = SupportAttachment
        fields = ['id', 'fileUrl', 'fileName', 'fileType', 'created_at']

class SupportCommentSerializer(serializers.ModelSerializer):
    author = UserMinSerializer(read_only=True)
    attachments = SupportAttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = SupportComment
        fields = ['id', 'text', 'author', 'created_at', 'attachments']

class SupportCategorySerializer(serializers.ModelSerializer):
    parent_name = serializers.ReadOnlyField(source='parent.name')
    default_tech_name = serializers.ReadOnlyField(source='defaultTech.username')

    class Meta:
        model = SupportCategory
        fields = '__all__'

class SupportTicketSerializer(serializers.ModelSerializer):
    creator = UserMinSerializer(read_only=True)
    assignedTech = UserMinSerializer(read_only=True)
    category = SupportCategorySerializer(read_only=True)
    attachments = SupportAttachmentSerializer(many=True, read_only=True)
    comments = SupportCommentSerializer(many=True, read_only=True)

    class Meta:
        model = SupportTicket
        fields = '__all__'