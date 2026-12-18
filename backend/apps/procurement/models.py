"""Ingredient requirements, supplier inventory, procurement orders, and delivery GPS tracking."""

from django.db import models
from django.db.models import Q

from apps.accounts.models import SupplierProfile
from apps.bookings.models import FunctionBooking
from apps.common.models import TimeStampedUUIDModel
from apps.workforce.models import SupplierAssignment


class ProcurementOrderStatus(models.TextChoices):
    PENDING = "PENDING", "Pending Supplier Confirmation"
    ACCEPTED = "ACCEPTED", "Accepted"
    REJECTED = "REJECTED", "Rejected"
    PREPARING = "PREPARING", "Preparing Order"
    DISPATCHED = "DISPATCHED", "Out for Delivery"
    DELIVERED = "DELIVERED", "Delivered"
    CANCELLED = "CANCELLED", "Cancelled"


class IngredientRequirement(TimeStampedUUIDModel):
    """Calculated/approved raw ingredient quantities required for a FunctionBooking."""

    booking = models.ForeignKey(
        FunctionBooking,
        on_delete=models.CASCADE,
        related_name="ingredient_requirements",
    )
    ingredient_name = models.CharField(max_length=150, db_index=True)
    category = models.CharField(max_length=80, blank=True)
    predicted_quantity = models.DecimalField(max_digits=10, decimal_places=2)
    approved_quantity = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    unit = models.CharField(max_length=30, default="kg")
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "ingredient_requirements"
        constraints = [
            models.UniqueConstraint(
                fields=["booking", "ingredient_name", "unit"],
                name="uniq_booking_ingredient_unit",
            ),
            models.CheckConstraint(
                condition=Q(predicted_quantity__gt=0),
                name="chk_ing_req_positive_qty",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.ingredient_name} ({self.predicted_quantity} {self.unit})"


class SupplierInventory(TimeStampedUUIDModel):
    """Live stock catalog maintained by each Supplier."""

    supplier = models.ForeignKey(
        SupplierProfile,
        on_delete=models.CASCADE,
        related_name="inventory_items",
    )
    ingredient_name = models.CharField(max_length=150, db_index=True)
    category = models.CharField(max_length=80, blank=True)
    available_quantity = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    unit = models.CharField(max_length=30, default="kg")
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    is_in_stock = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "supplier_inventory"
        constraints = [
            models.UniqueConstraint(
                fields=["supplier", "ingredient_name", "unit"],
                name="uniq_supplier_item_unit",
            ),
            models.CheckConstraint(
                condition=Q(available_quantity__gte=0) & Q(unit_price__gte=0),
                name="chk_inventory_non_negative",
            ),
        ]
        indexes = [
            models.Index(fields=["ingredient_name", "is_in_stock"], name="idx_inv_name_stock"),
        ]

    def __str__(self) -> str:
        return f"{self.supplier.business_name}: {self.ingredient_name} ({self.available_quantity} {self.unit})"


class ProcurementOrder(TimeStampedUUIDModel):
    """Formal supply order dispatched to an assigned Supplier for a FunctionBooking."""

    order_number = models.CharField(max_length=32, unique=True, db_index=True)
    booking = models.ForeignKey(
        FunctionBooking,
        on_delete=models.CASCADE,
        related_name="procurement_orders",
    )
    supplier = models.ForeignKey(
        SupplierProfile,
        on_delete=models.PROTECT,
        related_name="procurement_orders",
    )
    supplier_assignment = models.ForeignKey(
        SupplierAssignment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="procurement_orders",
    )
    items_summary = models.JSONField(default=list, help_text="Ordered ingredients, quantities, and unit prices.")
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(
        max_length=20,
        choices=ProcurementOrderStatus.choices,
        default=ProcurementOrderStatus.PENDING,
        db_index=True,
    )
    expected_delivery_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "procurement_orders"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(total_amount__gte=0),
                name="chk_proc_order_non_neg_total",
            ),
        ]
        indexes = [
            models.Index(fields=["supplier", "status"], name="idx_proc_sup_status"),
            models.Index(fields=["booking", "status"], name="idx_proc_book_status"),
        ]

    def __str__(self) -> str:
        return f"{self.order_number} ({self.status})"


class DeliveryTracking(TimeStampedUUIDModel):
    """Permission-gated real-time delivery GPS state linked 1:1 to a ProcurementOrder."""

    procurement_order = models.OneToOneField(
        ProcurementOrder,
        on_delete=models.CASCADE,
        related_name="delivery_tracking",
    )
    driver_name = models.CharField(max_length=120, blank=True)
    driver_phone = models.CharField(max_length=20, blank=True)
    vehicle_number = models.CharField(max_length=40, blank=True)
    current_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    current_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    is_location_sharing_enabled = models.BooleanField(default=False, db_index=True)
    estimated_arrival_at = models.DateTimeField(null=True, blank=True)
    last_ping_at = models.DateTimeField(null=True, blank=True)
    status_note = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "delivery_tracking"

    def __str__(self) -> str:
        return f"DeliveryTracking({self.procurement_order.order_number}, sharing={self.is_location_sharing_enabled})"
