"""Head Chef and Supplier assignment models with recommendation scores and consent-gated chef GPS."""

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.accounts.models import HeadChefProfile, SupplierProfile
from apps.bookings.models import FunctionBooking
from apps.common.models import TimeStampedUUIDModel


class AssignmentStatus(models.TextChoices):
    PENDING_RESPONSE = "PENDING_RESPONSE", "Pending Response"
    ACCEPTED = "ACCEPTED", "Accepted"
    REJECTED = "REJECTED", "Rejected"
    REASSIGNED = "REASSIGNED", "Reassigned / Superseded"


class ChefAssignment(TimeStampedUUIDModel):
    """Links an approved FunctionBooking to a recommended/assigned HeadChefProfile."""

    booking = models.ForeignKey(
        FunctionBooking,
        on_delete=models.CASCADE,
        related_name="chef_assignments",
    )
    head_chef = models.ForeignKey(
        HeadChefProfile,
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="dispatched_chef_assignments",
    )
    recommendation_score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    recommendation_reason = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=20,
        choices=AssignmentStatus.choices,
        default=AssignmentStatus.PENDING_RESPONSE,
        db_index=True,
    )
    response_note = models.TextField(blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    # Privacy-first optional Head Chef GPS sharing when authorized for event coordination
    is_location_sharing_enabled = models.BooleanField(default=False)
    current_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    current_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    location_updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "chef_assignments"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["booking", "head_chef"],
                condition=Q(status__in=["PENDING_RESPONSE", "ACCEPTED"]),
                name="uniq_active_chef_assignment",
            ),
        ]
        indexes = [
            models.Index(fields=["head_chef", "status"], name="idx_chef_assign_status"),
            models.Index(fields=["booking", "status"], name="idx_booking_chef_status"),
        ]

    def __str__(self) -> str:
        return f"ChefAssignment({self.booking.booking_reference} -> {self.head_chef.user.full_name}: {self.status})"


class SupplierAssignment(TimeStampedUUIDModel):
    """Links an approved FunctionBooking to a recommended/assigned SupplierProfile."""

    booking = models.ForeignKey(
        FunctionBooking,
        on_delete=models.CASCADE,
        related_name="supplier_assignments",
    )
    supplier = models.ForeignKey(
        SupplierProfile,
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="dispatched_supplier_assignments",
    )
    recommendation_score = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    recommendation_reason = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=20,
        choices=AssignmentStatus.choices,
        default=AssignmentStatus.PENDING_RESPONSE,
        db_index=True,
    )
    response_note = models.TextField(blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "supplier_assignments"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["booking", "supplier"],
                condition=Q(status__in=["PENDING_RESPONSE", "ACCEPTED"]),
                name="uniq_active_supplier_assignment",
            ),
        ]
        indexes = [
            models.Index(fields=["supplier", "status"], name="idx_sup_assign_status"),
            models.Index(fields=["booking", "status"], name="idx_booking_sup_status"),
        ]

    def __str__(self) -> str:
        return f"SupplierAssignment({self.booking.booking_reference} -> {self.supplier.business_name}: {self.status})"
