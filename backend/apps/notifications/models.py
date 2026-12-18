"""Persistent notification model for all four user roles."""

from django.conf import settings
from django.db import models

from apps.bookings.models import FunctionBooking
from apps.common.models import TimeStampedUUIDModel


class NotificationType(models.TextChoices):
    BOOKING_UPDATE = "BOOKING_UPDATE", "Booking Update"
    ASSIGNMENT_REQUEST = "ASSIGNMENT_REQUEST", "Assignment Request"
    ASSIGNMENT_RESPONSE = "ASSIGNMENT_RESPONSE", "Assignment Response"
    DELIVERY_UPDATE = "DELIVERY_UPDATE", "Delivery Update"
    STAGE_PROGRESS = "STAGE_PROGRESS", "Event Stage Progress"
    SYSTEM_ALERT = "SYSTEM_ALERT", "System Alert"


class Notification(TimeStampedUUIDModel):
    """In-app notification persisted in PostgreSQL and pushed over WebSockets."""

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    booking = models.ForeignKey(
        FunctionBooking,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
    )
    notification_type = models.CharField(
        max_length=30,
        choices=NotificationType.choices,
        default=NotificationType.SYSTEM_ALERT,
        db_index=True,
    )
    title = models.CharField(max_length=180)
    message = models.TextField()
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "is_read", "-created_at"], name="idx_notif_recipient_unread"),
        ]

    def __str__(self) -> str:
        return f"Notification({self.recipient.email}: {self.title})"
