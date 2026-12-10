"""
URL configuration for bc_backend project.
...
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from clientes.views import lista_registros
from rest_framework_simplejwt.views import TokenRefreshView  # Quitamos TokenObtainPairView de aquí
from saga.views import CustomTokenObtainPairView
from saga.mfa import MfaLoginView, MfaConfigurarView, MfaConfirmarView


urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('saga.saga_urls')),
    path('api/helpdesk/', include('helpdesk.urls')),
    path('api/registros/', lista_registros, name='lista_registros'),
    path('api/rpp/', include('rpp.urls')),

    # Login (paso 1) y verificación en dos pasos
    path('api/login/', CustomTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/login/mfa/', MfaLoginView.as_view(), name='mfa_login'),
    path('api/mfa/configurar/', MfaConfigurarView.as_view(), name='mfa_configurar'),
    path('api/mfa/confirmar/', MfaConfirmarView.as_view(), name='mfa_confirmar'),

    # Endpoint para refrescar el token
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)