"""Intelligent candidate scoring, assignment locking, and rejection fallback service."""

from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import HeadChefProfile, SupplierProfile
from apps.bookings.models import BookingStatus, FunctionBooking
from apps.common.exceptions import BusinessRuleError
from apps.common.utils import haversine_distance_km, log_audit_event
from apps.notifications.models import NotificationType
from apps.notifications.services import create_notification, notify_caterers
from apps.procurement.models import IngredientRequirement, SupplierInventory
from apps.tracking.models import EventStage
from apps.tracking.services import record_event_stage
from apps.workforce.models import AssignmentStatus, ChefAssignment, SupplierAssignment


def _has_time_overlap(b1_start, b1_end, b2_start, b2_end) -> bool:
    return b1_start < b2_end and b2_start < b1_end


def recommend_head_chefs(*, booking: FunctionBooking, limit: int = 5) -> list[dict]:
    """Rank available Head Chefs for an approved booking with transparent scoring factors."""
    if booking.status != BookingStatus.APPROVED:
        raise BusinessRuleError("Workforce recommendations require an APPROVED booking.")

    event_date_iso = booking.event_date.isoformat()
    venue_loc = getattr(booking, "location", None)

    already_attempted_ids = set(
        ChefAssignment.objects.filter(
            booking=booking,
            status__in=[
                AssignmentStatus.PENDING_RESPONSE,
                AssignmentStatus.ACCEPTED,
                AssignmentStatus.REJECTED,
            ],
        ).values_list("head_chef_id", flat=True)
    )

    same_date_assignments = ChefAssignment.objects.filter(
        booking__event_date=booking.event_date,
        status__in=[AssignmentStatus.PENDING_RESPONSE, AssignmentStatus.ACCEPTED],
    ).select_related("booking")

    busy_chef_ids = set()
    for assign in same_date_assignments:
        if _has_time_overlap(
            booking.start_time,
            booking.end_time,
            assign.booking.start_time,
            assign.booking.end_time,
        ):
            busy_chef_ids.add(assign.head_chef_id)

    candidates = (
        HeadChefProfile.objects.filter(
            is_available=True,
            user__is_active=True,
            max_guest_capacity__gte=booking.expected_guest_count,
        )
        .exclude(id__in=already_attempted_ids | busy_chef_ids)
        .select_related("user")
    )

    ranked = []
    for chef in candidates:
        if event_date_iso in (chef.unavailable_dates or []):
            continue

        exp_score = min(25.0, float(chef.experience_years) * 2.5)
        rating_score = float(chef.average_rating) * 5.0
        capacity_score = 20.0

        distance_km = None
        if venue_loc and chef.base_latitude is not None and chef.base_longitude is not None:
            distance_km = haversine_distance_km(
                chef.base_latitude,
                chef.base_longitude,
                venue_loc.latitude,
                venue_loc.longitude,
            )
            distance_score = max(0.0, 20.0 - (distance_km * 0.4))
        else:
            distance_score = 10.0

        skills_text = " ".join([str(s).lower() for s in (chef.skills or [])] + [chef.specialties.lower()])
        skill_bonus = 10.0 if booking.food_category.lower() in skills_text or booking.function_category.lower() in skills_text else 5.0

        total_score = round(exp_score + rating_score + capacity_score + distance_score + skill_bonus, 2)
        ranked.append(
            {
                "head_chef_id": str(chef.id),
                "full_name": chef.user.full_name,
                "experience_years": chef.experience_years,
                "max_guest_capacity": chef.max_guest_capacity,
                "average_rating": str(chef.average_rating),
                "skills": chef.skills,
                "distance_km": distance_km,
                "score": total_score,
                "reason": {
                    "experience_pts": round(exp_score, 1),
                    "rating_pts": round(rating_score, 1),
                    "distance_pts": round(distance_score, 1),
                    "capacity_pts": capacity_score,
                    "skill_pts": skill_bonus,
                },
            }
        )

    ranked.sort(key=lambda item: item["score"], reverse=True)
    return ranked[:limit]


def recommend_suppliers(*, booking: FunctionBooking, limit: int = 5) -> list[dict]:
    """Rank available Suppliers using stock coverage, daily capacity, distance, and rating."""
    if booking.status != BookingStatus.APPROVED:
        raise BusinessRuleError("Supplier recommendations require an APPROVED booking.")

    venue_loc = getattr(booking, "location", None)
    required_ingredients = list(IngredientRequirement.objects.filter(booking=booking))
    required_names = [req.ingredient_name.lower() for req in required_ingredients]

    already_attempted_ids = set(
        SupplierAssignment.objects.filter(
            booking=booking,
            status__in=[
                AssignmentStatus.PENDING_RESPONSE,
                AssignmentStatus.ACCEPTED,
                AssignmentStatus.REJECTED,
            ],
        ).values_list("supplier_id", flat=True)
    )

    candidates = (
        SupplierProfile.objects.filter(is_available=True, user__is_active=True)
        .exclude(id__in=already_attempted_ids)
        .select_related("user")
    )

    ranked = []
    for supplier in candidates:
        active_on_date = SupplierAssignment.objects.filter(
            supplier=supplier,
            booking__event_date=booking.event_date,
            status__in=[AssignmentStatus.PENDING_RESPONSE, AssignmentStatus.ACCEPTED],
        ).count()
        if active_on_date >= supplier.daily_delivery_capacity:
            continue

        inv_items = SupplierInventory.objects.filter(supplier=supplier, is_in_stock=True, available_quantity__gt=0)
        inv_names = {item.ingredient_name.lower() for item in inv_items}

        if required_names:
            matched = sum(1 for name in required_names if any(name in inv or inv in name for inv in inv_names))
            stock_ratio = matched / len(required_names)
        else:
            stock_ratio = 0.5
        stock_score = stock_ratio * 40.0

        distance_km = None
        if venue_loc and supplier.base_latitude is not None and supplier.base_longitude is not None:
            distance_km = haversine_distance_km(
                supplier.base_latitude,
                supplier.base_longitude,
                venue_loc.latitude,
                venue_loc.longitude,
            )
            if distance_km > supplier.service_radius_km:
                continue
            distance_score = max(0.0, 25.0 - (distance_km * 0.5))
        else:
            distance_score = 12.5

        rating_score = float(supplier.average_rating) * 5.0
        capacity_headroom = ((supplier.daily_delivery_capacity - active_on_date) / max(1, supplier.daily_delivery_capacity)) * 10.0

        total_score = round(stock_score + distance_score + rating_score + capacity_headroom, 2)
        ranked.append(
            {
                "supplier_id": str(supplier.id),
                "business_name": supplier.business_name,
                "average_rating": str(supplier.average_rating),
                "daily_delivery_capacity": supplier.daily_delivery_capacity,
                "active_deliveries_on_date": active_on_date,
                "distance_km": distance_km,
                "stock_match_ratio": round(stock_ratio, 2),
                "score": total_score,
                "reason": {
                    "stock_pts": round(stock_score, 1),
                    "distance_pts": round(distance_score, 1),
                    "rating_pts": round(rating_score, 1),
                    "capacity_pts": round(capacity_headroom, 1),
                },
            }
        )

    ranked.sort(key=lambda item: item["score"], reverse=True)
    return ranked[:limit]


@transaction.atomic
def assign_head_chef(
    *,
    booking: FunctionBooking,
    head_chef_id,
    caterer_user,
    recommendation_score: Decimal = Decimal("0"),
    recommendation_reason: dict | None = None,
) -> ChefAssignment:
    """Confirm and dispatch a Head Chef assignment inside an atomic row lock."""
    if booking.status != BookingStatus.APPROVED:
        raise BusinessRuleError("Head Chefs can only be assigned to APPROVED bookings.")

    chef = HeadChefProfile.objects.select_for_update().get(id=head_chef_id)
    if not chef.is_available:
        raise BusinessRuleError("Selected Head Chef is currently marked unavailable.")

    if booking.event_date.isoformat() in (chef.unavailable_dates or []):
        raise BusinessRuleError("Selected Head Chef is unavailable on the event date.")

    overlapping = ChefAssignment.objects.filter(
        head_chef=chef,
        booking__event_date=booking.event_date,
        status__in=[AssignmentStatus.PENDING_RESPONSE, AssignmentStatus.ACCEPTED],
    ).select_related("booking")
    for other in overlapping:
        if other.booking_id != booking.id and _has_time_overlap(
            booking.start_time, booking.end_time, other.booking.start_time, other.booking.end_time
        ):
            raise BusinessRuleError("Selected Head Chef already has an overlapping assignment on this date.")

    assignment = ChefAssignment.objects.create(
        booking=booking,
        head_chef=chef,
        assigned_by=caterer_user,
        recommendation_score=recommendation_score,
        recommendation_reason=recommendation_reason or {},
        status=AssignmentStatus.PENDING_RESPONSE,
    )

    create_notification(
        recipient=chef.user,
        booking=booking,
        notification_type=NotificationType.ASSIGNMENT_REQUEST,
        title="New Head Chef Duty Assignment",
        message=f"You have been assigned to {booking.function_name} ({booking.booking_reference}) on {booking.event_date}. Please accept or reject.",
    )
    log_audit_event(
        actor=caterer_user,
        action="CHEF_ASSIGNED",
        target_model="ChefAssignment",
        target_id=str(assignment.id),
        after_state={"booking": booking.booking_reference, "head_chef": chef.user.full_name},
    )
    return assignment


@transaction.atomic
def assign_supplier(
    *,
    booking: FunctionBooking,
    supplier_id,
    caterer_user,
    recommendation_score: Decimal = Decimal("0"),
    recommendation_reason: dict | None = None,
) -> SupplierAssignment:
    """Confirm and dispatch a Supplier assignment inside an atomic row lock."""
    if booking.status != BookingStatus.APPROVED:
        raise BusinessRuleError("Suppliers can only be assigned to APPROVED bookings.")

    supplier = SupplierProfile.objects.select_for_update().get(id=supplier_id)
    if not supplier.is_available:
        raise BusinessRuleError("Selected Supplier is currently marked unavailable.")

    assignment = SupplierAssignment.objects.create(
        booking=booking,
        supplier=supplier,
        assigned_by=caterer_user,
        recommendation_score=recommendation_score,
        recommendation_reason=recommendation_reason or {},
        status=AssignmentStatus.PENDING_RESPONSE,
    )

    create_notification(
        recipient=supplier.user,
        booking=booking,
        notification_type=NotificationType.ASSIGNMENT_REQUEST,
        title="New Supply Assignment",
        message=f"Supply request for {booking.function_name} ({booking.booking_reference}) on {booking.event_date}. Please accept or reject.",
    )
    log_audit_event(
        actor=caterer_user,
        action="SUPPLIER_ASSIGNED",
        target_model="SupplierAssignment",
        target_id=str(assignment.id),
        after_state={"booking": booking.booking_reference, "supplier": supplier.business_name},
    )
    return assignment


@transaction.atomic
def respond_to_chef_assignment(
    *,
    assignment: ChefAssignment,
    chef_user,
    decision: str,
    note: str = "",
) -> dict:
    """Handle Head Chef ACCEPT / REJECT and compute fallback candidates on rejection."""
    if assignment.head_chef.user_id != chef_user.id:
        raise BusinessRuleError("You can only respond to your own duty assignments.")
    if assignment.status != AssignmentStatus.PENDING_RESPONSE:
        raise BusinessRuleError("This assignment has already been responded to.")

    assignment.response_note = note
    assignment.responded_at = timezone.now()

    fallback = []
    if decision == "ACCEPT":
        assignment.status = AssignmentStatus.ACCEPTED
        assignment.save(update_fields=["status", "response_note", "responded_at", "updated_at"])
        record_event_stage(
            booking=assignment.booking,
            stage_number=EventStage.HEAD_CHEF_ASSIGNED,
            actor=chef_user,
            notes=f"Head Chef {chef_user.full_name} accepted the duty.",
        )
        # If a supplier already accepted earlier, advance Stage 5 cleanly
        if assignment.booking.supplier_assignments.filter(status=AssignmentStatus.ACCEPTED).exists():
            record_event_stage(
                booking=assignment.booking,
                stage_number=EventStage.SUPPLIERS_ASSIGNED,
                actor=chef_user,
                notes="Supplier assignment confirmed following Head Chef acceptance.",
            )
        notify_caterers(
            title="Head Chef Accepted Assignment",
            message=f"{chef_user.full_name} accepted {assignment.booking.booking_reference}.",
            notification_type=NotificationType.ASSIGNMENT_RESPONSE,
            booking=assignment.booking,
        )
    elif decision == "REJECT":
        assignment.status = AssignmentStatus.REJECTED
        assignment.save(update_fields=["status", "response_note", "responded_at", "updated_at"])
        fallback = recommend_head_chefs(booking=assignment.booking, limit=3)
        fallback_names = ", ".join(c["full_name"] for c in fallback) or "No immediate matches"
        notify_caterers(
            title="Head Chef Rejected Assignment",
            message=f"{chef_user.full_name} rejected {assignment.booking.booking_reference}. Suggested backups: {fallback_names}.",
            notification_type=NotificationType.ASSIGNMENT_RESPONSE,
            booking=assignment.booking,
        )
    else:
        raise BusinessRuleError("Decision must be ACCEPT or REJECT.")

    log_audit_event(
        actor=chef_user,
        action=f"CHEF_ASSIGNMENT_{decision}",
        target_model="ChefAssignment",
        target_id=str(assignment.id),
        after_state={"status": assignment.status, "note": note},
    )
    return {"assignment": assignment, "fallback_candidates": fallback}


@transaction.atomic
def respond_to_supplier_assignment(
    *,
    assignment: SupplierAssignment,
    supplier_user,
    decision: str,
    note: str = "",
) -> dict:
    """Handle Supplier ACCEPT / REJECT and compute fallback suppliers on rejection."""
    if assignment.supplier.user_id != supplier_user.id:
        raise BusinessRuleError("You can only respond to your own supply assignments.")
    if assignment.status != AssignmentStatus.PENDING_RESPONSE:
        raise BusinessRuleError("This assignment has already been responded to.")

    assignment.response_note = note
    assignment.responded_at = timezone.now()

    fallback = []
    if decision == "ACCEPT":
        assignment.status = AssignmentStatus.ACCEPTED
        assignment.save(update_fields=["status", "response_note", "responded_at", "updated_at"])
        # Record Stage 5 only if Stage 4 is already recorded (otherwise Chef ACCEPT records Stage 5)
        if assignment.booking.progress_stages.filter(stage_number=EventStage.HEAD_CHEF_ASSIGNED).exists():
            record_event_stage(
                booking=assignment.booking,
                stage_number=EventStage.SUPPLIERS_ASSIGNED,
                actor=supplier_user,
                notes=f"Supplier {assignment.supplier.business_name} accepted the supply request.",
            )
        notify_caterers(
            title="Supplier Accepted Assignment",
            message=f"{assignment.supplier.business_name} accepted {assignment.booking.booking_reference}.",
            notification_type=NotificationType.ASSIGNMENT_RESPONSE,
            booking=assignment.booking,
        )
    elif decision == "REJECT":
        assignment.status = AssignmentStatus.REJECTED
        assignment.save(update_fields=["status", "response_note", "responded_at", "updated_at"])
        fallback = recommend_suppliers(booking=assignment.booking, limit=3)
        fallback_names = ", ".join(s["business_name"] for s in fallback) or "No immediate matches"
        notify_caterers(
            title="Supplier Rejected Assignment",
            message=f"{assignment.supplier.business_name} rejected {assignment.booking.booking_reference}. Suggested backups: {fallback_names}.",
            notification_type=NotificationType.ASSIGNMENT_RESPONSE,
            booking=assignment.booking,
        )
    else:
        raise BusinessRuleError("Decision must be ACCEPT or REJECT.")

    log_audit_event(
        actor=supplier_user,
        action=f"SUPPLIER_ASSIGNMENT_{decision}",
        target_model="SupplierAssignment",
        target_id=str(assignment.id),
        after_state={"status": assignment.status, "note": note},
    )
    return {"assignment": assignment, "fallback_candidates": fallback}
