"""Service layer enforcing the 11-stage EventProgress workflow."""

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import UserRole
from apps.bookings.models import BookingStatus, FunctionBooking
from apps.common.exceptions import BusinessRuleError
from apps.common.utils import log_audit_event
from apps.notifications.models import NotificationType
from apps.notifications.services import create_notification
from apps.tracking.broadcast import broadcast_to_group
from apps.tracking.models import EventProgress, EventStage

STAGE_ALLOWED_ROLES: dict[int, set[str]] = {
    EventStage.INGREDIENT_PROCUREMENT: {UserRole.SUPPLIER, UserRole.CATERER},
    EventStage.INGREDIENT_DELIVERY: {UserRole.SUPPLIER, UserRole.CATERER},
    EventStage.KITCHEN_PREPARATION: {UserRole.HEAD_CHEF, UserRole.CATERER},
    EventStage.FOOD_PREPARATION_COMPLETED: {UserRole.HEAD_CHEF, UserRole.CATERER},
    EventStage.EVENT_SERVICE_STARTED: {UserRole.HEAD_CHEF, UserRole.CATERER},
    EventStage.FUNCTION_COMPLETED: {UserRole.CATERER},
}


@transaction.atomic
def record_event_stage(
    *,
    booking: FunctionBooking,
    stage_number: int,
    actor,
    notes: str = "",
    enforce_sequence: bool = True,
) -> EventProgress:
    """Record a progress milestone cleanly, preventing duplicates or illegal skips."""
    if stage_number not in EventStage.values:
        raise BusinessRuleError(f"Invalid event stage number: {stage_number}.")

    existing = EventProgress.objects.filter(booking=booking, stage_number=stage_number).first()
    if existing:
        return existing

    if enforce_sequence and stage_number > 1:
        has_prev = EventProgress.objects.filter(
            booking=booking,
            stage_number=stage_number - 1,
        ).exists()
        if not has_prev:
            raise BusinessRuleError(
                f"Cannot record stage {stage_number} before stage {stage_number - 1} is completed."
            )

    stage_label = EventStage(stage_number).label
    progress = EventProgress.objects.create(
        booking=booking,
        stage_number=stage_number,
        stage_name=stage_label,
        updated_by=actor,
        notes=notes,
        occurred_at=timezone.now(),
    )

    if stage_number == EventStage.FUNCTION_COMPLETED:
        booking.status = BookingStatus.COMPLETED
        booking.save(update_fields=["status", "updated_at"])

    create_notification(
        recipient=booking.client,
        booking=booking,
        notification_type=NotificationType.STAGE_PROGRESS,
        title=f"Event Update: {stage_label}",
        message=f"Booking {booking.booking_reference} reached Stage {stage_number}: {stage_label}.",
    )

    log_audit_event(
        actor=actor,
        action=f"EVENT_STAGE_{stage_number}",
        target_model="FunctionBooking",
        target_id=str(booking.id),
        after_state={"stage_number": stage_number, "stage_name": stage_label},
    )

    broadcast_to_group(
        f"booking_{booking.id}",
        "stage_updated",
        {
            "booking_id": str(booking.id),
            "booking_status": booking.status,
            "stage_number": stage_number,
            "stage_name": stage_label,
            "notes": notes,
            "occurred_at": progress.occurred_at.isoformat(),
        },
    )
    return progress


def advance_stage_by_user(
    *,
    booking: FunctionBooking,
    stage_number: int,
    actor,
    notes: str = "",
) -> EventProgress:
    """Allow authorized operational roles to advance Stages 6..11."""
    if booking.status not in {BookingStatus.APPROVED, BookingStatus.COMPLETED}:
        raise BusinessRuleError("Event progress can only advance for approved bookings.")

    allowed_roles = STAGE_ALLOWED_ROLES.get(stage_number)
    if not allowed_roles or actor.role not in allowed_roles:
        raise BusinessRuleError("You are not authorized to advance this event stage.")

    if actor.role == UserRole.HEAD_CHEF:
        if not booking.chef_assignments.filter(head_chef__user=actor, status="ACCEPTED").exists():
            raise BusinessRuleError("Only an accepted Head Chef for this booking can update kitchen stages.")

    if actor.role == UserRole.SUPPLIER:
        if not booking.supplier_assignments.filter(supplier__user=actor, status="ACCEPTED").exists():
            raise BusinessRuleError("Only an accepted Supplier for this booking can update procurement stages.")

    return record_event_stage(
        booking=booking,
        stage_number=stage_number,
        actor=actor,
        notes=notes,
        enforce_sequence=actor.role != UserRole.CATERER,
    )
