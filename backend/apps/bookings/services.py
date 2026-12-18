"""Business logic for booking submission, Caterer approval gate, and client resubmission."""

import uuid

from django.db import transaction
from django.utils import timezone

from apps.bookings.models import (
    BookingMenu,
    BookingStatus,
    FunctionBooking,
    FunctionLocation,
)
from apps.common.exceptions import BusinessRuleError
from apps.common.utils import log_audit_event
from apps.ml_engine.services import generate_workforce_and_ingredient_prediction
from apps.notifications.models import NotificationType
from apps.notifications.services import create_notification, notify_caterers
from apps.tracking.models import EventStage
from apps.tracking.services import record_event_stage


def _generate_booking_reference() -> str:
    return f"SC-{timezone.now().year}-{uuid.uuid4().hex[:6].upper()}"


@transaction.atomic
def create_booking(*, client_user, validated_data: dict, ip_address: str | None = None) -> FunctionBooking:
    """Create a new FunctionBooking in PENDING status and log Stage 1."""
    location_data = validated_data.pop("location")
    menus_data = validated_data.pop("menus", [])

    booking = FunctionBooking.objects.create(
        booking_reference=_generate_booking_reference(),
        client=client_user,
        status=BookingStatus.PENDING,
        **validated_data,
    )
    FunctionLocation.objects.create(booking=booking, **location_data)

    if menus_data:
        BookingMenu.objects.bulk_create(
            [
                BookingMenu(
                    booking=booking,
                    menu_item_id=item["menu_item_id"],
                    servings_count=item["servings_count"],
                    custom_notes=item.get("custom_notes", ""),
                )
                for item in menus_data
            ]
        )

    record_event_stage(
        booking=booking,
        stage_number=EventStage.BOOKING_SUBMITTED,
        actor=client_user,
        notes="Client submitted booking request.",
    )

    notify_caterers(
        title="New Booking Request",
        message=f"{client_user.full_name} submitted {booking.function_name} ({booking.booking_reference}) for {booking.event_date}.",
        notification_type=NotificationType.BOOKING_UPDATE,
        booking=booking,
    )

    log_audit_event(
        actor=client_user,
        action="BOOKING_SUBMITTED",
        target_model="FunctionBooking",
        target_id=str(booking.id),
        after_state={"status": booking.status, "reference": booking.booking_reference},
        ip_address=ip_address,
    )
    return booking


@transaction.atomic
def review_booking(
    *,
    booking: FunctionBooking,
    caterer_user,
    action: str,
    remarks: str = "",
    ip_address: str | None = None,
) -> FunctionBooking:
    """Caterer-only decision gate. Approval unlocks Stage 2 and triggers ML prediction (Stage 3)."""
    if booking.status != BookingStatus.PENDING:
        raise BusinessRuleError(f"Only PENDING bookings can be reviewed (current status: {booking.status}).")

    previous_status = booking.status
    booking.reviewed_by = caterer_user
    booking.caterer_remarks = remarks

    if action == "APPROVE":
        booking.status = BookingStatus.APPROVED
        booking.approved_at = timezone.now()
        booking.save(update_fields=["status", "reviewed_by", "caterer_remarks", "approved_at", "updated_at"])

        record_event_stage(
            booking=booking,
            stage_number=EventStage.BOOKING_APPROVED,
            actor=caterer_user,
            notes=remarks or "Booking approved by Caterer.",
        )
        # Immediately execute explainable ML baseline prediction (Stage 3)
        generate_workforce_and_ingredient_prediction(booking=booking, actor=caterer_user)

        create_notification(
            recipient=booking.client,
            booking=booking,
            notification_type=NotificationType.BOOKING_UPDATE,
            title="Booking Approved",
            message=f"Your booking {booking.booking_reference} has been approved! Workforce planning is underway.",
        )
    elif action == "REJECT":
        booking.status = BookingStatus.REJECTED
        booking.save(update_fields=["status", "reviewed_by", "caterer_remarks", "updated_at"])
        create_notification(
            recipient=booking.client,
            booking=booking,
            notification_type=NotificationType.BOOKING_UPDATE,
            title="Booking Rejected",
            message=f"Your booking {booking.booking_reference} was rejected. Remarks: {remarks or 'N/A'}",
        )
    elif action == "REQUEST_MODIFICATION":
        booking.status = BookingStatus.MODIFICATION_REQUESTED
        booking.save(update_fields=["status", "reviewed_by", "caterer_remarks", "updated_at"])
        create_notification(
            recipient=booking.client,
            booking=booking,
            notification_type=NotificationType.BOOKING_UPDATE,
            title="Modifications Requested",
            message=f"Caterer requested updates to {booking.booking_reference}: {remarks}",
        )
    else:
        raise BusinessRuleError(f"Unsupported review action: {action}")

    log_audit_event(
        actor=caterer_user,
        action=f"BOOKING_{action}",
        target_model="FunctionBooking",
        target_id=str(booking.id),
        before_state={"status": previous_status},
        after_state={"status": booking.status, "remarks": remarks},
        ip_address=ip_address,
    )
    return booking


@transaction.atomic
def resubmit_booking(*, booking: FunctionBooking, client_user, validated_data: dict) -> FunctionBooking:
    """Allow Client to revise a booking when Caterer requested modifications."""
    if booking.client_id != client_user.id:
        raise BusinessRuleError("You can only modify your own booking.")
    if booking.status != BookingStatus.MODIFICATION_REQUESTED:
        raise BusinessRuleError("Only bookings with MODIFICATION_REQUESTED status can be edited and resubmitted.")

    location_data = validated_data.pop("location", None)
    menus_data = validated_data.pop("menus", None)

    for attr, value in validated_data.items():
        setattr(booking, attr, value)
    booking.status = BookingStatus.PENDING
    booking.save()

    if location_data:
        FunctionLocation.objects.update_or_create(booking=booking, defaults=location_data)

    if menus_data is not None:
        booking.booking_menus.all().delete()
        BookingMenu.objects.bulk_create(
            [
                BookingMenu(
                    booking=booking,
                    menu_item_id=item["menu_item_id"],
                    servings_count=item["servings_count"],
                    custom_notes=item.get("custom_notes", ""),
                )
                for item in menus_data
            ]
        )

    notify_caterers(
        title="Booking Resubmitted",
        message=f"{client_user.full_name} updated and resubmitted {booking.booking_reference}.",
        notification_type=NotificationType.BOOKING_UPDATE,
        booking=booking,
    )
    return booking
