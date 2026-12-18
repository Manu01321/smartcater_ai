"""11-stage real-time event progress tracking model."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.bookings.models import FunctionBooking
from apps.common.models import TimeStampedUUIDModel


class EventStage(models.IntegerChoices):
    BOOKING_SUBMITTED = 1, "Booking Submitted"
    BOOKING_APPROVED = 2, "Booking Approved"
    ML_PREDICTION_COMPLETED = 3, "ML Workforce Prediction Completed"
    HEAD_CHEF_ASSIGNED = 4, "Head Chef Assigned"
    SUPPLIERS_ASSIGNED = 5, "Suppliers Assigned"
    INGREDIENT_PROCUREMENT = 6, "Ingredient Procurement"
    INGREDIENT_DELIVERY = 7, "Ingredient Delivery"
    KITCHEN_PREPARATION = 8, "Kitchen Preparation"
    FOOD_PREPARATION_COMPLETED = 9, "Food Preparation Completed"
    EVENT_SERVICE_STARTED = 10, "Event Service Started"
    FUNCTION_COMPLETED = 11, "Function Completed"


class EventProgress(TimeStampedUUIDModel):
    """Records each completed milestone in the 11-stage event timeline."""

    booking = models.ForeignKey(
        FunctionBooking,
        on_delete=models.CASCADE,
        related_name="progress_stages",
    )
    stage_number = models.PositiveSmallIntegerField(
        choices=EventStage.choices,
        validators=[MinValueValidator(1), MaxValueValidator(11)],
    )
    stage_name = models.CharField(max_length=100)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="event_stage_updates",
    )
    notes = models.TextField(blank=True)
    occurred_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "event_progress"
        ordering = ["booking", "stage_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["booking", "stage_number"],
                name="uniq_booking_stage_number",
            ),
            models.CheckConstraint(
                condition=Q(stage_number__gte=1) & Q(stage_number__lte=11),
                name="chk_event_stage_range",
            ),
        ]
        indexes = [
            models.Index(fields=["booking", "stage_number"], name="idx_progress_booking_stage"),
        ]

    def __str__(self) -> str:
        return f"{self.booking.booking_reference} - Stage {self.stage_number}: {self.stage_name}"
