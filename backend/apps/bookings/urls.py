"""URL routes for menus and function bookings."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.bookings.views import FunctionBookingViewSet, MenuItemViewSet

router = DefaultRouter()
router.register("menus/items", MenuItemViewSet, basename="menu-items")
router.register("bookings", FunctionBookingViewSet, basename="bookings")

urlpatterns = [
    path("", include(router.urls)),
]
