"""Reusable Role-Based Access Control (RBAC) permission classes."""

from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.accounts.models import UserRole


class HasRolePermission(BasePermission):
    """Base permission checking authenticated user against allowed roles."""

    allowed_roles: tuple[str, ...] = ()

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.role in self.allowed_roles)


class IsCaterer(HasRolePermission):
    allowed_roles = (UserRole.CATERER,)


class IsClient(HasRolePermission):
    allowed_roles = (UserRole.CLIENT,)


class IsHeadChef(HasRolePermission):
    allowed_roles = (UserRole.HEAD_CHEF,)


class IsSupplier(HasRolePermission):
    allowed_roles = (UserRole.SUPPLIER,)


class IsCatererOrReadOnly(BasePermission):
    """Allow authenticated reads; restrict writes to Caterer (Super Admin)."""

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role == UserRole.CATERER
