"""Serializers for inventory, ingredient requirements, orders, and privacy-safe delivery tracking."""

from decimal import Decimal

from rest_framework import serializers

from apps.procurement.models import (
    DeliveryTracking,
    IngredientRequirement,
    ProcurementOrder,
    ProcurementOrderStatus,
    SupplierInventory,
)


class SupplierInventorySerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.business_name", read_only=True)

    class Meta:
        model = SupplierInventory
        fields = [
            "id",
            "supplier",
            "supplier_name",
            "ingredient_name",
            "category",
            "available_quantity",
            "unit",
            "unit_price",
            "is_in_stock",
            "updated_at",
        ]
        read_only_fields = ["id", "supplier", "supplier_name", "updated_at"]


class IngredientRequirementSerializer(serializers.ModelSerializer):
    class Meta:
        model = IngredientRequirement
        fields = [
            "id",
            "booking",
            "ingredient_name",
            "category",
            "predicted_quantity",
            "approved_quantity",
            "unit",
            "notes",
        ]
        read_only_fields = ["id", "booking"]


class DeliveryTrackingSerializer(serializers.ModelSerializer):
    """Privacy-safe delivery view: hides GPS coordinates unless sharing is explicitly active."""

    class Meta:
        model = DeliveryTracking
        fields = [
            "driver_name",
            "vehicle_number",
            "is_location_sharing_enabled",
            "current_latitude",
            "current_longitude",
            "estimated_arrival_at",
            "last_ping_at",
            "status_note",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        order_status = instance.procurement_order.status
        if not instance.is_location_sharing_enabled or order_status != ProcurementOrderStatus.DISPATCHED:
            data["current_latitude"] = None
            data["current_longitude"] = None
        return data


class ProcurementOrderSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.business_name", read_only=True)
    booking_reference = serializers.CharField(source="booking.booking_reference", read_only=True)
    delivery_tracking = DeliveryTrackingSerializer(read_only=True)

    class Meta:
        model = ProcurementOrder
        fields = [
            "id",
            "order_number",
            "booking",
            "booking_reference",
            "supplier",
            "supplier_name",
            "items_summary",
            "total_amount",
            "status",
            "expected_delivery_at",
            "delivered_at",
            "delivery_tracking",
            "created_at",
        ]
        read_only_fields = fields


class OrderItemInputSerializer(serializers.Serializer):
    ingredient_name = serializers.CharField(max_length=150)
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))
    unit = serializers.CharField(max_length=30, default="kg")
    unit_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.00"))


class ProcurementOrderCreateSerializer(serializers.Serializer):
    booking_id = serializers.UUIDField()
    supplier_id = serializers.UUIDField()
    items_summary = OrderItemInputSerializer(many=True, min_length=1)
    expected_delivery_at = serializers.DateTimeField(required=False, allow_null=True)


class ProcurementStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ProcurementOrderStatus.choices)
    status_note = serializers.CharField(required=False, allow_blank=True, default="")


class DeliveryLocationUpdateSerializer(serializers.Serializer):
    is_location_sharing_enabled = serializers.BooleanField()
    current_latitude = serializers.DecimalField(max_digits=9, decimal_places=6, required=False, allow_null=True)
    current_longitude = serializers.DecimalField(max_digits=9, decimal_places=6, required=False, allow_null=True)
    driver_name = serializers.CharField(max_length=120, required=False, allow_blank=True)
    vehicle_number = serializers.CharField(max_length=40, required=False, allow_blank=True)
    estimated_arrival_at = serializers.DateTimeField(required=False, allow_null=True)
    status_note = serializers.CharField(max_length=255, required=False, allow_blank=True)
