"""Business logic for procurement orders, stock deduction, and permission-gated delivery tracking."""

import uuid
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import SupplierProfile
from apps.bookings.models import BookingStatus, FunctionBooking
from apps.common.exceptions import BusinessRuleError
from apps.common.utils import log_audit_event
from apps.notifications.models import NotificationType
from apps.notifications.services import create_notification, notify_caterers
from apps.procurement.models import (
    DeliveryTracking,
    ProcurementOrder,
    ProcurementOrderStatus,
    SupplierInventory,
)
from apps.tracking.models import EventStage
from apps.tracking.services import record_event_stage
from apps.workforce.models import AssignmentStatus, SupplierAssignment


@transaction.atomic
def create_procurement_order(
    *,
    booking: FunctionBooking,
    supplier_id,
    items_summary: list[dict],
    expected_delivery_at=None,
    caterer_user,
) -> ProcurementOrder:
    """Create a formal ProcurementOrder for an accepted Supplier and initialize DeliveryTracking."""
    if booking.status != BookingStatus.APPROVED:
        raise BusinessRuleError("Procurement orders require an APPROVED booking.")

    assignment = SupplierAssignment.objects.filter(
        booking=booking,
        supplier_id=supplier_id,
        status=AssignmentStatus.ACCEPTED,
    ).first()
    if not assignment:
        raise BusinessRuleError("Selected Supplier must have an ACCEPTED assignment for this booking first.")

    supplier = SupplierProfile.objects.select_for_update().get(id=supplier_id)
    total_amount = Decimal("0.00")
    sanitized_items = []
    for item in items_summary:
        qty = Decimal(str(item.get("quantity", 0)))
        price = Decimal(str(item.get("unit_price", 0)))
        total_amount += qty * price
        sanitized_items.append(
            {
                "ingredient_name": item.get("ingredient_name", ""),
                "quantity": str(qty),
                "unit": item.get("unit", "kg"),
                "unit_price": str(price),
            }
        )

    order = ProcurementOrder.objects.create(
        order_number=f"PO-{timezone.now().year}-{uuid.uuid4().hex[:6].upper()}",
        booking=booking,
        supplier=supplier,
        supplier_assignment=assignment,
        items_summary=sanitized_items,
        total_amount=total_amount.quantize(Decimal("0.01")),
        status=ProcurementOrderStatus.PENDING,
        expected_delivery_at=expected_delivery_at,
    )
    DeliveryTracking.objects.create(procurement_order=order, is_location_sharing_enabled=False)

    create_notification(
        recipient=supplier.user,
        booking=booking,
        notification_type=NotificationType.DELIVERY_UPDATE,
        title="New Procurement Order",
        message=f"Procurement order {order.order_number} created for {booking.booking_reference}.",
    )
    log_audit_event(
        actor=caterer_user,
        action="PROCUREMENT_ORDER_CREATED",
        target_model="ProcurementOrder",
        target_id=str(order.id),
        after_state={"order_number": order.order_number, "total_amount": str(order.total_amount)},
    )
    return order


@transaction.atomic
def update_procurement_order_status(
    *,
    order: ProcurementOrder,
    actor,
    new_status: str,
    status_note: str = "",
) -> ProcurementOrder:
    """Update order status, deduct stock on preparation, and advance Stages 6–7."""
    if order.supplier.user_id != actor.id and actor.role != "CATERER":
        raise BusinessRuleError("Only the assigned Supplier or Caterer can update this order.")

    allowed_transitions = {
        ProcurementOrderStatus.PENDING: {ProcurementOrderStatus.ACCEPTED, ProcurementOrderStatus.REJECTED},
        ProcurementOrderStatus.ACCEPTED: {ProcurementOrderStatus.PREPARING, ProcurementOrderStatus.CANCELLED},
        ProcurementOrderStatus.PREPARING: {ProcurementOrderStatus.DISPATCHED},
        ProcurementOrderStatus.DISPATCHED: {ProcurementOrderStatus.DELIVERED},
    }
    valid_next = allowed_transitions.get(order.status, set())
    if new_status not in valid_next:
        raise BusinessRuleError(f"Invalid transition from {order.status} to {new_status}.")

    previous_status = order.status
    order.status = new_status

    if new_status == ProcurementOrderStatus.PREPARING:
        # Deduct available inventory quantities safely when matching stock records exist
        for item in order.items_summary:
            inv = (
                SupplierInventory.objects.select_for_update()
                .filter(
                    supplier=order.supplier,
                    ingredient_name__iexact=item.get("ingredient_name", ""),
                    unit=item.get("unit", "kg"),
                )
                .first()
            )
            if inv:
                req_qty = Decimal(str(item.get("quantity", 0)))
                if inv.available_quantity < req_qty:
                    raise BusinessRuleError(
                        f"Insufficient stock for {inv.ingredient_name}: available {inv.available_quantity} {inv.unit}."
                    )
                inv.available_quantity -= req_qty
                inv.is_in_stock = inv.available_quantity > 0
                inv.save(update_fields=["available_quantity", "is_in_stock", "updated_at"])

        record_event_stage(
            booking=order.booking,
            stage_number=EventStage.INGREDIENT_PROCUREMENT,
            actor=actor,
            notes=status_note or f"Supplier preparing order {order.order_number}.",
        )

    elif new_status == ProcurementOrderStatus.DISPATCHED:
        record_event_stage(
            booking=order.booking,
            stage_number=EventStage.INGREDIENT_DELIVERY,
            actor=actor,
            notes=status_note or f"Order {order.order_number} dispatched for delivery.",
        )

    elif new_status == ProcurementOrderStatus.DELIVERED:
        order.delivered_at = timezone.now()
        tracking = getattr(order, "delivery_tracking", None)
        if tracking:
            # Automatically turn off live GPS sharing once delivery completes for privacy
            tracking.is_location_sharing_enabled = False
            tracking.status_note = status_note or "Delivered to event venue."
            tracking.save(update_fields=["is_location_sharing_enabled", "status_note", "updated_at"])
        SupplierProfile.objects.filter(id=order.supplier_id).update(
            completed_orders_count=order.supplier.completed_orders_count + 1
        )

    order.save()
    notify_caterers(
        title=f"Order {order.order_number} -> {new_status}",
        message=f"{order.supplier.business_name} updated {order.order_number} to {new_status}.",
        notification_type=NotificationType.DELIVERY_UPDATE,
        booking=order.booking,
    )
    log_audit_event(
        actor=actor,
        action="PROCUREMENT_STATUS_UPDATED",
        target_model="ProcurementOrder",
        target_id=str(order.id),
        before_state={"status": previous_status},
        after_state={"status": new_status},
    )
    return order
