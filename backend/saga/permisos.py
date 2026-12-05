"""
Permisos de la API.

- Usuarios de SAGA (login con JWT, "Authorization: Bearer ..."): sin restriccion extra.
- Token estatico ("Authorization: Token ..."): es el que el SBC tiene escrito en su HTML.
  Solo puede hacer GET a las 3 rutas que el SBC realmente usa. Si alguien lo copia del
  codigo fuente, no puede leer ni modificar nada mas.
"""
from rest_framework.authtoken.models import Token
from rest_framework.permissions import BasePermission

RUTAS_SBC = (
    "/api/tramites-completo/estado_cuenta_cliente/",
    "/api/tramites-completo/por_estatus/",
    "/api/compromisos/por_cliente/",
)


class TokenSoloSBC(BasePermission):
    message = "Este token solo puede consultar los datos del portal SBC."

    def has_permission(self, request, view):
        if not isinstance(request.auth, Token):
            return True  # JWT u otra autenticacion: no se restringe aqui
        return request.method == "GET" and request.path in RUTAS_SBC