"""API views for viewing and advancing the 11-stage event timeline."""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.bookings.models import FunctionBooking
from apps.common.utils import haversine_distance_km
from apps.procurement.models import ProcurementOrderStatus
from apps.tracking.models import EventProgress, EventStage
from apps.tracking.serializers import AdvanceStageSerializer, EventProgressSerializer
from apps.tracking.services import advance_stage_by_user
from apps.workforce.models import AssignmentStatus


def _user_can_view_booking(user, booking: FunctionBooking) -> bool:
    if user.role == UserRole.CATERER:
        return True
    if user.role == UserRole.CLIENT and booking.client_id == user.id:
        return True
    if user.role == UserRole.HEAD_CHEF:
        return booking.chef_assignments.filter(head_chef__user=user).exists()
    if user.role == UserRole.SUPPLIER:
        return booking.supplier_assignments.filter(supplier__user=user).exists()
    return False


class BookingProgressTimelineView(APIView):
    """Return all completed stages plus a full 11-stage roadmap for a booking."""

    permission_classes = [IsAuthenticated]

    def get(self, request, booking_id):
        booking = get_object_or_404(FunctionBooking, id=booking_id)
        if not _user_can_view_booking(request.user, booking):
            return Response({"detail": "Not authorized to view this booking timeline."}, status=status.HTTP_403_FORBIDDEN)

        completed_qs = EventProgress.objects.filter(booking=booking).select_related("updated_by")
        completed_map = {stage.stage_number: EventProgressSerializer(stage).data for stage in completed_qs}

        timeline = []
        for num, label in EventStage.choices:
            entry = completed_map.get(num)
            timeline.append(
                {
                    "stage_number": num,
                    "stage_name": label,
                    "is_completed": entry is not None,
                    "details": entry,
                }
            )
        venue = getattr(booking, "location", None)
        venue_payload = (
            {
                "venue_name": venue.venue_name,
                "address_line": venue.address_line,
                "city": venue.city,
                "latitude": str(venue.latitude),
                "longitude": str(venue.longitude),
            }
            if venue
            else None
        )

        deliveries = []
        for order in booking.procurement_orders.select_related("supplier", "delivery_tracking"):
            dt = getattr(order, "delivery_tracking", None)
            sharing_active = bool(
                dt and dt.is_location_sharing_enabled and order.status == ProcurementOrderStatus.DISPATCHED
            )
            dist_km = (
                haversine_distance_km(dt.current_latitude, dt.current_longitude, venue.latitude, venue.longitude)
                if sharing_active and venue and dt.current_latitude is not None
                else None
            )
            eta_minutes = max(5, round((dist_km / 30.0) * 60)) if dist_km is not None else None
            deliveries.append(
                {
                    "order_id": str(order.id),
                    "order_number": order.order_number,
                    "supplier_name": order.supplier.business_name,
                    "status": order.status,
                    "is_location_sharing_enabled": sharing_active,
                    "current_latitude": str(dt.current_latitude) if sharing_active and dt.current_latitude is not None else None,
                    "current_longitude": str(dt.current_longitude) if sharing_active and dt.current_longitude is not None else None,
                    "distance_to_venue_km": dist_km,
                    "estimated_eta_minutes": eta_minutes,
                    "status_note": dt.status_note if dt else "",
                }
            )

        chefs = []
        for assign in booking.chef_assignments.filter(
            status=AssignmentStatus.ACCEPTED,
            is_location_sharing_enabled=True,
        ).select_related("head_chef__user"):
            if assign.current_latitude is not None and assign.current_longitude is not None:
                chefs.append(
                    {
                        "assignment_id": str(assign.id),
                        "chef_name": assign.head_chef.user.full_name,
                        "current_latitude": str(assign.current_latitude),
                        "current_longitude": str(assign.current_longitude),
                    }
                )

        return Response(
            {
                "booking_id": str(booking.id),
                "booking_reference": booking.booking_reference,
                "booking_status": booking.status,
                "current_stage": max(completed_map.keys()) if completed_map else 0,
                "timeline": timeline,
                "map_context": {
                    "venue": venue_payload,
                    "deliveries": deliveries,
                    "authorized_chefs": chefs,
                },
            }
        )


class AdvanceBookingStageView(APIView):
    """Advance an event stage (authorized operational roles only)."""

    permission_classes = [IsAuthenticated]

    def post(self, request, booking_id):
        booking = get_object_or_404(FunctionBooking, id=booking_id)
        serializer = AdvanceStageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        progress = advance_stage_by_user(
            booking=booking,
            stage_number=serializer.validated_data["stage_number"],
            actor=request.user,
            notes=serializer.validated_data.get("notes", ""),
        )
        return Response(EventProgressSerializer(progress).data, status=status.HTTP_201_CREATED)
