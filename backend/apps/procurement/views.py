"""API views for supplier inventory, ingredient requirements, orders, and GPS delivery updates."""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import SupplierProfile, UserRole
from apps.accounts.permissions import IsCaterer, IsSupplier
from apps.bookings.models import FunctionBooking
from apps.procurement.models import (
    DeliveryTracking,
    IngredientRequirement,
    ProcurementOrder,
    SupplierInventory,
)
from apps.procurement.serializers import (
    DeliveryLocationUpdateSerializer,
    DeliveryTrackingSerializer,
    IngredientRequirementSerializer,
    ProcurementOrderCreateSerializer,
    ProcurementOrderSerializer,
    ProcurementStatusUpdateSerializer,
    SupplierInventorySerializer,
)
from apps.procurement.services import (
    create_procurement_order,
    update_procurement_order_status,
)
from apps.tracking.broadcast import broadcast_to_group


class SupplierInventoryViewSet(viewsets.ModelViewSet):
    """Suppliers manage their own catalog; Caterer can inspect all supplier stock."""

    permission_classes = [IsAuthenticated]
    serializer_class = SupplierInventorySerializer

    def get_queryset(self):
        qs = SupplierInventory.objects.select_related("supplier")
        if self.request.user.role == UserRole.CATERER:
            return qs
        if self.request.user.role == UserRole.SUPPLIER:
            return qs.filter(supplier__user=self.request.user)
        return qs.none()

    def perform_create(self, serializer):
        supplier = get_object_or_404(SupplierProfile, user=self.request.user)
        qty = serializer.validated_data.get("available_quantity", 0)
        serializer.save(supplier=supplier, is_in_stock=qty > 0)

    def create(self, request, *args, **kwargs):
        if request.user.role != UserRole.SUPPLIER:
            return Response({"detail": "Only Suppliers can manage stock inventory."}, status=status.HTTP_403_FORBIDDEN)
        return super().create(request, *args, **kwargs)


class BookingIngredientListView(generics.ListAPIView):
    """List ingredient requirements for a booking (Caterer, assigned Chef, or assigned Supplier)."""

    permission_classes = [IsAuthenticated]
    serializer_class = IngredientRequirementSerializer

    def get_queryset(self):
        booking_id = self.kwargs["booking_id"]
        user = self.request.user
        booking = get_object_or_404(FunctionBooking, id=booking_id)

        allowed = (
            user.role == UserRole.CATERER
            or (user.role == UserRole.HEAD_CHEF and booking.chef_assignments.filter(head_chef__user=user).exists())
            or (user.role == UserRole.SUPPLIER and booking.supplier_assignments.filter(supplier__user=user).exists())
        )
        if not allowed:
            return IngredientRequirement.objects.none()
        return IngredientRequirement.objects.filter(booking=booking).order_by("category", "ingredient_name")


class ProcurementOrderViewSet(viewsets.GenericViewSet):
    """Role-scoped procurement orders and privacy-first delivery tracking."""

    permission_classes = [IsAuthenticated]
    serializer_class = ProcurementOrderSerializer

    def get_queryset(self):
        qs = ProcurementOrder.objects.select_related("booking", "supplier", "delivery_tracking")
        user = self.request.user
        if user.role == UserRole.CATERER:
            return qs
        if user.role == UserRole.SUPPLIER:
            return qs.filter(supplier__user=user)
        if user.role == UserRole.CLIENT:
            return qs.filter(booking__client=user)
        return qs.none()

    def list(self, request):
        queryset = self.get_queryset()
        booking_id = request.query_params.get("booking_id")
        if booking_id:
            queryset = queryset.filter(booking_id=booking_id)
        return Response(self.get_serializer(queryset, many=True).data)

    def retrieve(self, request, pk=None):
        order = get_object_or_404(self.get_queryset(), id=pk)
        return Response(self.get_serializer(order).data)

    def create(self, request):
        if request.user.role != UserRole.CATERER:
            return Response({"detail": "Only Caterer can create procurement orders."}, status=status.HTTP_403_FORBIDDEN)
        serializer = ProcurementOrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = get_object_or_404(FunctionBooking, id=serializer.validated_data["booking_id"])
        order = create_procurement_order(
            booking=booking,
            supplier_id=serializer.validated_data["supplier_id"],
            items_summary=serializer.validated_data["items_summary"],
            expected_delivery_at=serializer.validated_data.get("expected_delivery_at"),
            caterer_user=request.user,
        )
        return Response(ProcurementOrderSerializer(order).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="status")
    def update_status(self, request, pk=None):
        order = get_object_or_404(self.get_queryset(), id=pk)
        serializer = ProcurementStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_procurement_order_status(
            order=order,
            actor=request.user,
            new_status=serializer.validated_data["status"],
            status_note=serializer.validated_data["status_note"],
        )
        return Response(ProcurementOrderSerializer(updated).data)

    @action(detail=True, methods=["post"], permission_classes=[IsSupplier], url_path="location")
    def update_location(self, request, pk=None):
        order = get_object_or_404(ProcurementOrder, id=pk, supplier__user=request.user)
        serializer = DeliveryLocationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        tracking, _ = DeliveryTracking.objects.get_or_create(procurement_order=order)
        tracking.is_location_sharing_enabled = data["is_location_sharing_enabled"]
        for field in ["driver_name", "vehicle_number", "estimated_arrival_at", "status_note"]:
            if field in data:
                setattr(tracking, field, data[field])

        if tracking.is_location_sharing_enabled:
            tracking.current_latitude = data.get("current_latitude")
            tracking.current_longitude = data.get("current_longitude")
            tracking.last_ping_at = timezone.now()
        else:
            tracking.current_latitude = None
            tracking.current_longitude = None

        tracking.save()
        sharing_visible = tracking.is_location_sharing_enabled and order.status == "DISPATCHED"
        broadcast_to_group(
            f"booking_{order.booking_id}",
            "delivery_location_updated",
            {
                "order_id": str(order.id),
                "order_number": order.order_number,
                "supplier_name": order.supplier.business_name,
                "status": order.status,
                "is_location_sharing_enabled": sharing_visible,
                "current_latitude": str(tracking.current_latitude) if sharing_visible and tracking.current_latitude is not None else None,
                "current_longitude": str(tracking.current_longitude) if sharing_visible and tracking.current_longitude is not None else None,
                "status_note": tracking.status_note,
            },
        )
        return Response(DeliveryTrackingSerializer(tracking).data)
