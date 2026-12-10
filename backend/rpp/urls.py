# rpp/urls.py  →  en el urls.py principal: path('api/rpp/', include('rpp.urls'))
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

app_name = 'rpp'

router = DefaultRouter()
router.register(r'afianzadoras', views.AfianzadoraRPPViewSet, basename='afianzadora')
router.register(r'oficinas', views.OficinaRPPViewSet, basename='oficina')
router.register(r'tipos-tramite', views.TipoTramiteRPPViewSet, basename='tipo-tramite')
router.register(r'tiempos-entrega', views.TiempoEntregaRPPViewSet, basename='tiempo-entrega')
router.register(r'estados', views.EstadoRPPViewSet, basename='estado')
router.register(r'municipios', views.MunicipioRPPViewSet, basename='municipio')
router.register(r'costos-municipio', views.CostoMunicipioRPPViewSet, basename='costo-municipio')
router.register(r'lotes', views.LoteRPPViewSet, basename='lote')
router.register(r'tramites', views.TramiteRPPViewSet, basename='tramite')

urlpatterns = [
    path('parametros-fiscales/', views.ParametrosFiscalesRPPView.as_view(), name='parametros-fiscales'),
    path('configuracion-correo/', views.ConfiguracionCorreoRPPView.as_view(), name='configuracion-correo'),
    path('', include(router.urls)),
]
