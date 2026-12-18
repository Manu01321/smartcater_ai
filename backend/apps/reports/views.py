"""API views for payments, financial summary analytics, post-event reviews, and audit logs."""

from decimal import Decimal

from django.db import transaction
from django.db.models import Avg, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import HeadChefProfile, SupplierProfile, UserRole
from apps.accounts.permissions import IsCaterer
from apps.bookings.models import BookingStatus, FunctionBooking
from apps.common.exceptions import BusinessRuleError
from apps.common.models import AuditLog
from apps.procurement.models import ProcurementOrder, ProcurementOrderStatus
from apps.reports.models import Payment, PaymentStatus, PaymentType, Review
from apps.reports.serializers import (
    AuditLogSerializer,
    PaymentSerializer,
    ReviewSerializer,
)
from apps.workforce.models import AssignmentStatus


class PaymentViewSet(viewsets.ModelViewSet):
    """Caterer manages payments; Clients can view their own booking payments."""

    permission_classes = [IsAuthenticated]
    serializer_class = PaymentSerializer

    def get_queryset(self):
        qs = Payment.objects.select_related("booking", "payer")
        if self.request.user.role == UserRole.CATERER:
            return qs
        if self.request.user.role == UserRole.CLIENT:
            return qs.filter(booking__client=self.request.user)
        return qs.none()

    def create(self, request, *args, **kwargs):
        if request.user.role != UserRole.CATERER:
            return Response({"detail": "Only Caterer can record payment entries."}, status=status.HTTP_403_FORBIDDEN)
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        booking = serializer.validated_data["booking"]
        paid_at = timezone.now() if serializer.validated_data.get("status") == PaymentStatus.COMPLETED else None
        serializer.save(payer=booking.client, paid_at=paid_at)


class FinancialSummaryView(APIView):
    """Caterer-only financial summary aggregating collected revenue, pending dues, and procurement spend."""

    permission_classes = [IsCaterer]

    def get(self, request):
        collected = (
            Payment.objects.filter(
                status=PaymentStatus.COMPLETED,
                payment_type__in=[PaymentType.ADVANCE, PaymentType.FINAL],
            ).aggregate(total=Sum("amount"))["total"]
            or Decimal("0.00")
        )
        refunded = (
            Payment.objects.filter(
                status=PaymentStatus.COMPLETED,
                payment_type=PaymentType.REFUND,
            ).aggregate(total=Sum("amount"))["total"]
            or Decimal("0.00")
        )
        pending = (
            Payment.objects.filter(status=PaymentStatus.PENDING).aggregate(total=Sum("amount"))["total"]
            or Decimal("0.00")
        )
        procurement_cost = (
            ProcurementOrder.objects.exclude(
                status__in=[ProcurementOrderStatus.REJECTED, ProcurementOrderStatus.CANCELLED]
            ).aggregate(total=Sum("total_amount"))["total"]
            or Decimal("0.00")
        )
        net_revenue = (collected - refunded).quantize(Decimal("0.01"))
        pending = pending.quantize(Decimal("0.01"))
        procurement_cost = procurement_cost.quantize(Decimal("0.01"))
        gross_margin = (net_revenue - procurement_cost).quantize(Decimal("0.01"))

        return Response(
            {
                "total_bookings": FunctionBooking.objects.count(),
                "completed_bookings": FunctionBooking.objects.filter(status=BookingStatus.COMPLETED).count(),
                "total_revenue_collected": str(net_revenue),
                "pending_payments": str(pending),
                "total_procurement_cost": str(procurement_cost),
                "estimated_gross_margin": str(gross_margin),
            }
        )


class ReviewViewSet(viewsets.ModelViewSet):
    """Clients submit reviews only after a booking reaches COMPLETED (Stage 11)."""

    permission_classes = [IsAuthenticated]
    serializer_class = ReviewSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = Review.objects.select_related("booking", "client")
        user = self.request.user
        if user.role == UserRole.CATERER:
            return qs
        if user.role == UserRole.CLIENT:
            return qs.filter(client=user)
        if user.role == UserRole.HEAD_CHEF:
            return qs.filter(
                booking__chef_assignments__head_chef__user=user,
                booking__chef_assignments__status=AssignmentStatus.ACCEPTED,
            ).distinct()
        if user.role == UserRole.SUPPLIER:
            return qs.filter(
                booking__supplier_assignments__supplier__user=user,
                booking__supplier_assignments__status=AssignmentStatus.ACCEPTED,
            ).distinct()
        return qs.none()

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        if request.user.role != UserRole.CLIENT:
            return Response({"detail": "Only Clients can submit event reviews."}, status=status.HTTP_403_FORBIDDEN)

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = serializer.validated_data["booking"]

        if booking.client_id != request.user.id:
            return Response({"detail": "You can only review your own booking."}, status=status.HTTP_403_FORBIDDEN)
        if booking.status != BookingStatus.COMPLETED:
            raise BusinessRuleError("Feedback can only be submitted after Stage 11 (Function Completed).")
        if Review.objects.filter(booking=booking).exists():
            raise BusinessRuleError("A review has already been submitted for this booking.")

        review = serializer.save(client=request.user)

        # Update accepted Head Chef & Supplier ratings automatically
        if review.head_chef_rating is not None:
            chef_ids = booking.chef_assignments.filter(status=AssignmentStatus.ACCEPTED).values_list("head_chef_id", flat=True)
            for chef_id in chef_ids:
                avg = (
                    Review.objects.filter(
                        booking__chef_assignments__head_chef_id=chef_id,
                        booking__chef_assignments__status=AssignmentStatus.ACCEPTED,
                        head_chef_rating__isnull=False,
                    ).aggregate(avg=Avg("head_chef_rating"))["avg"]
                    or 5.0
                )
                HeadChefProfile.objects.filter(id=chef_id).update(average_rating=round(Decimal(str(avg)), 2))

        if review.supplier_rating is not None:
            sup_ids = booking.supplier_assignments.filter(status=AssignmentStatus.ACCEPTED).values_list("supplier_id", flat=True)
            for sup_id in sup_ids:
                avg = (
                    Review.objects.filter(
                        booking__supplier_assignments__supplier_id=sup_id,
                        booking__supplier_assignments__status=AssignmentStatus.ACCEPTED,
                        supplier_rating__isnull=False,
                    ).aggregate(avg=Avg("supplier_rating"))["avg"]
                    or 5.0
                )
                SupplierProfile.objects.filter(id=sup_id).update(average_rating=round(Decimal(str(avg)), 2))

        return Response(self.get_serializer(review).data, status=status.HTTP_201_CREATED)


class AuditLogListView(generics.ListAPIView):
    """Caterer-only immutable audit log viewer."""

    permission_classes = [IsCaterer]
    serializer_class = AuditLogSerializer
    queryset = AuditLog.objects.select_related("actor").all()
