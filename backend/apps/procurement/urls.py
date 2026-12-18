"""URL routes for procurement inventory, ingredients, orders, and delivery GPS."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.procurement.views import (
    BookingIngredientListView,
    ProcurementOrderViewSet,
    SupplierInventoryViewSet,
)

router = DefaultRouter()
router.register("inventory", SupplierInventoryViewSet, basename="supplier-inventory")
router.register("orders", ProcurementOrderViewSet, basename="procurement-orders")

urlpatterns = [
    path("bookings/<uuid:booking_id>/ingredients/", BookingIngredientListView.as_view(), name="booking-ingredients"),
    path("", include(router.urls)),
]
