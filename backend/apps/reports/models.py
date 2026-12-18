"""Financial payments ledger and post-completion client review models."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from apps.bookings.models import FunctionBooking
from apps.common.models import TimeStampedUUIDModel


class PaymentType(models.TextChoices):
    ADVANCE = "ADVANCE", "Advance Deposit"
    FINAL = "FINAL", "Final Settlement"
    REFUND = "REFUND", "Refund"


class PaymentStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    COMPLETED = "COMPLETED", "Completed"
    FAILED = "FAILED", "Failed"
    REFUNDED = "REFUNDED", "Refunded"


class Payment(TimeStampedUUIDModel):
    """Financial transaction ledger tied to a FunctionBooking."""

    booking = models.ForeignKey(
        FunctionBooking,
        on_delete=models.PROTECT,
        related_name="payments",
    )
    payer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="payments",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_type = models.CharField(
        max_length=20,
        choices=PaymentType.choices,
        default=PaymentType.ADVANCE,
    )
    status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING,
        db_index=True,
    )
    transaction_reference = models.CharField(max_length=100, unique=True, db_index=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "payments"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="chk_payment_positive_amount",
            ),
        ]
        indexes = [
            models.Index(fields=["booking", "status"], name="idx_payment_booking_status"),
        ]

    def __str__(self) -> str:
        return f"Payment({self.transaction_reference}: {self.amount} {self.status})"


class Review(TimeStampedUUIDModel):
    """Post-event Client rating and feedback (1:1 per completed FunctionBooking)."""

    booking = models.OneToOneField(
        FunctionBooking,
        on_delete=models.CASCADE,
        related_name="review",
    )
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="submitted_reviews",
    )
    overall_rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    head_chef_rating = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    supplier_rating = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    comment = models.TextField(blank=True)

    class Meta:
        db_table = "reviews"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(overall_rating__gte=1) & Q(overall_rating__lte=5),
                name="chk_review_overall_rating_range",
            ),
            models.CheckConstraint(
                condition=Q(head_chef_rating__isnull=True)
                | (Q(head_chef_rating__gte=1) & Q(head_chef_rating__lte=5)),
                name="chk_review_chef_rating_range",
            ),
            models.CheckConstraint(
                condition=Q(supplier_rating__isnull=True)
                | (Q(supplier_rating__gte=1) & Q(supplier_rating__lte=5)),
                name="chk_review_supplier_rating_range",
            ),
        ]

    def __str__(self) -> str:
        return f"Review({self.booking.booking_reference}: {self.overall_rating}/5)"
