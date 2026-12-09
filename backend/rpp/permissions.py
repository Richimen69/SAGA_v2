from rest_framework.permissions import SAFE_METHODS, BasePermission


class SoloAdminEscribe(BasePermission):
    """Catálogos: cualquier usuario autenticado consulta; solo staff crea/modifica/borra."""

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        return request.method in SAFE_METHODS or u.is_staff
