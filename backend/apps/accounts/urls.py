"""URL routes for authentication and role profiles."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.accounts.views import (
    CatererClientDirectoryViewSet,
    CatererHeadChefDirectoryViewSet,
    CatererSupplierDirectoryViewSet,
    CurrentUserView,
    LoginView,
    LogoutView,
    MyCatererProfileView,
    MyClientProfileView,
    MyHeadChefProfileView,
    MySupplierProfileView,
    RefreshTokenView,
    RegisterView,
)

router = DefaultRouter()
router.register("directory/clients", CatererClientDirectoryViewSet, basename="directory-clients")
router.register("directory/head-chefs", CatererHeadChefDirectoryViewSet, basename="directory-head-chefs")
router.register("directory/suppliers", CatererSupplierDirectoryViewSet, basename="directory-suppliers")

urlpatterns = [
    path("auth/register/", RegisterView.as_view(), name="auth-register"),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/token/refresh/", RefreshTokenView.as_view(), name="auth-refresh"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("auth/me/", CurrentUserView.as_view(), name="auth-me"),
    path("profiles/client/", MyClientProfileView.as_view(), name="profile-client"),
    path("profiles/caterer/", MyCatererProfileView.as_view(), name="profile-caterer"),
    path("profiles/head-chef/", MyHeadChefProfileView.as_view(), name="profile-head-chef"),
    path("profiles/supplier/", MySupplierProfileView.as_view(), name="profile-supplier"),
    path("profiles/", include(router.urls)),
]
