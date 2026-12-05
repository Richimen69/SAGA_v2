from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    SupportTicketViewSet, 
    SupportCommentViewSet, 
    SupportMetricsViewSet,
    SupportCategoryViewSet, 
    get_tech_users         
)

router = DefaultRouter()
router.register(r'tickets', SupportTicketViewSet, basename='ticket')
router.register(r'comments', SupportCommentViewSet, basename='comment')
router.register(r'metrics', SupportMetricsViewSet, basename='metrics')

# 3. Registra las categorías en el router
router.register(r'categories', SupportCategoryViewSet, basename='category')

urlpatterns = [
    path('', include(router.urls)),
    
    # 4. Agrega la ruta de los técnicos (Fuera del router porque es una función)
    path('techs/', get_tech_users, name='tech-users'),
]