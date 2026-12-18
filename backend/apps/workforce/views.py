"""API views for candidate recommendations, assignments, accept/reject, and chef location."""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.accounts.permissions import IsCaterer, IsHeadChef, IsSupplier
from apps.bookings.models import FunctionBooking
from apps.tracking.broadcast import broadcast_to_group
from apps.workforce.models import AssignmentStatus, ChefAssignment, SupplierAssignment
from apps.workforce.serializers import (
    AssignChefInputSerializer,
    AssignSupplierInputSerializer,
    AssignmentResponseInputSerializer,
    ChefAssignmentSerializer,
    ChefLocationUpdateSerializer,
    SupplierAssignmentSerializer,
)
from apps.workforce.services import (
    assign_head_chef,
    assign_supplier,
    recommend_head_chefs,
    recommend_suppliers,
    respond_to_chef_assignment,
    respond_to_supplier_assignment,
)


class BookingRecommendationsView(APIView):
    """Caterer-only view returning ranked Head Chefs and Suppliers for a booking."""

    permission_classes = [IsCaterer]

    def get(self, request, booking_id):
        booking = get_object_or_404(FunctionBooking, id=booking_id)
        return Response(
            {
                "booking_id": str(booking.id),
                "head_chefs": recommend_head_chefs(booking=booking),
                "suppliers": recommend_suppliers(booking=booking),
            }
        )


class ChefAssignmentListCreateView(generics.ListCreateAPIView):
    """Caterer lists/creates chef assignments; Head Chef views only their own."""

    permission_classes = [IsAuthenticated]
    serializer_class = ChefAssignmentSerializer

    def get_queryset(self):
        qs = ChefAssignment.objects.select_related("booking", "head_chef__user")
        if self.request.user.role == UserRole.CATERER:
            booking_id = self.request.query_params.get("booking_id")
            return qs.filter(booking_id=booking_id) if booking_id else qs
        if self.request.user.role == UserRole.HEAD_CHEF:
            return qs.filter(head_chef__user=self.request.user)
        return qs.none()

    def post(self, request, *args, **kwargs):
        if request.user.role != UserRole.CATERER:
            return Response({"detail": "Only Caterer can assign Head Chefs."}, status=status.HTTP_403_FORBIDDEN)
        serializer = AssignChefInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = get_object_or_404(FunctionBooking, id=serializer.validated_data["booking_id"])
        assignment = assign_head_chef(
            booking=booking,
            head_chef_id=serializer.validated_data["head_chef_id"],
            caterer_user=request.user,
            recommendation_score=serializer.validated_data["recommendation_score"],
            recommendation_reason=serializer.validated_data["recommendation_reason"],
        )
        return Response(ChefAssignmentSerializer(assignment).data, status=status.HTTP_201_CREATED)


class SupplierAssignmentListCreateView(generics.ListCreateAPIView):
    """Caterer lists/creates supplier assignments; Supplier views only their own."""

    permission_classes = [IsAuthenticated]
    serializer_class = SupplierAssignmentSerializer

    def get_queryset(self):
        qs = SupplierAssignment.objects.select_related("booking", "supplier")
        if self.request.user.role == UserRole.CATERER:
            booking_id = self.request.query_params.get("booking_id")
            return qs.filter(booking_id=booking_id) if booking_id else qs
        if self.request.user.role == UserRole.SUPPLIER:
            return qs.filter(supplier__user=self.request.user)
        return qs.none()

    def post(self, request, *args, **kwargs):
        if request.user.role != UserRole.CATERER:
            return Response({"detail": "Only Caterer can assign Suppliers."}, status=status.HTTP_403_FORBIDDEN)
        serializer = AssignSupplierInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = get_object_or_404(FunctionBooking, id=serializer.validated_data["booking_id"])
        assignment = assign_supplier(
            booking=booking,
            supplier_id=serializer.validated_data["supplier_id"],
            caterer_user=request.user,
            recommendation_score=serializer.validated_data["recommendation_score"],
            recommendation_reason=serializer.validated_data["recommendation_reason"],
        )
        return Response(SupplierAssignmentSerializer(assignment).data, status=status.HTTP_201_CREATED)


class RespondChefAssignmentView(APIView):
    permission_classes = [IsHeadChef]

    def post(self, request, pk):
        assignment = get_object_or_404(ChefAssignment, id=pk)
        serializer = AssignmentResponseInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = respond_to_chef_assignment(
            assignment=assignment,
            chef_user=request.user,
            decision=serializer.validated_data["decision"],
            note=serializer.validated_data["note"],
        )
        return Response(
            {
                "assignment": ChefAssignmentSerializer(result["assignment"]).data,
                "fallback_candidates": result["fallback_candidates"],
            }
        )


class RespondSupplierAssignmentView(APIView):
    permission_classes = [IsSupplier]

    def post(self, request, pk):
        assignment = get_object_or_404(SupplierAssignment, id=pk)
        serializer = AssignmentResponseInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = respond_to_supplier_assignment(
            assignment=assignment,
            supplier_user=request.user,
            decision=serializer.validated_data["decision"],
            note=serializer.validated_data["note"],
        )
        return Response(
            {
                "assignment": SupplierAssignmentSerializer(result["assignment"]).data,
                "fallback_candidates": result["fallback_candidates"],
            }
        )


class ChefLocationUpdateView(APIView):
    """Privacy-first opt-in GPS sharing endpoint for an accepted Head Chef."""

    permission_classes = [IsHeadChef]

    def post(self, request, pk):
        assignment = get_object_or_404(
            ChefAssignment,
            id=pk,
            head_chef__user=request.user,
            status=AssignmentStatus.ACCEPTED,
        )
        serializer = ChefLocationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        assignment.is_location_sharing_enabled = data["is_location_sharing_enabled"]
        if assignment.is_location_sharing_enabled:
            assignment.current_latitude = data.get("current_latitude")
            assignment.current_longitude = data.get("current_longitude")
            assignment.location_updated_at = timezone.now()
        else:
            assignment.current_latitude = None
            assignment.current_longitude = None
        assignment.save(
            update_fields=[
                "is_location_sharing_enabled",
                "current_latitude",
                "current_longitude",
                "location_updated_at",
                "updated_at",
            ]
        )
        broadcast_to_group(
            f"booking_{assignment.booking_id}",
            "chef_location_updated",
            {
                "assignment_id": str(assignment.id),
                "chef_name": assignment.head_chef.user.full_name,
                "is_location_sharing_enabled": assignment.is_location_sharing_enabled,
                "current_latitude": str(assignment.current_latitude) if assignment.is_location_sharing_enabled and assignment.current_latitude is not None else None,
                "current_longitude": str(assignment.current_longitude) if assignment.is_location_sharing_enabled and assignment.current_longitude is not None else None,
            },
        )
        return Response(ChefAssignmentSerializer(assignment).data)
