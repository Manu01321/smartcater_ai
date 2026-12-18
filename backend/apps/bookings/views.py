"""API views for MenuItems and FunctionBookings with strict RBAC scoping."""

from django.shortcuts import get_object_or_404
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import UserRole
from apps.accounts.permissions import IsCaterer, IsCatererOrReadOnly, IsClient
from apps.bookings.models import FunctionBooking, MenuItem
from apps.bookings.serializers import (
    BookingReviewActionSerializer,
    CatererBookingSerializer,
    ClientBookingSerializer,
    FunctionBookingCreateSerializer,
    MenuItemSerializer,
)
from apps.bookings.services import create_booking, resubmit_booking, review_booking
from apps.common.utils import get_client_ip


class MenuItemViewSet(viewsets.ModelViewSet):
    """Master menu catalog: readable by all authenticated users, writable only by Caterer."""

    permission_classes = [IsCatererOrReadOnly]
    serializer_class = MenuItemSerializer

    def get_queryset(self):
        qs = MenuItem.objects.all()
        if self.request.user.role != UserRole.CATERER:
            qs = qs.filter(is_active=True)
        return qs


class FunctionBookingViewSet(viewsets.GenericViewSet):
    """Role-isolated booking endpoints for Clients and Caterers."""

    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        base = FunctionBooking.objects.select_related("location", "client", "reviewed_by").prefetch_related(
            "booking_menus__menu_item",
            "chef_assignments__head_chef__user",
            "supplier_assignments__supplier",
            "progress_stages",
        )
        user = self.request.user
        if user.role == UserRole.CATERER:
            return base
        if user.role == UserRole.CLIENT:
            return base.filter(client=user)
        if user.role == UserRole.HEAD_CHEF:
            return base.filter(chef_assignments__head_chef__user=user).distinct()
        if user.role == UserRole.SUPPLIER:
            return base.filter(supplier_assignments__supplier__user=user).distinct()
        return base.none()

    def get_serializer_class(self):
        if self.request.user.role == UserRole.CATERER:
            return CatererBookingSerializer
        return ClientBookingSerializer

    def list(self, request):
        queryset = self.get_queryset()
        status_filter = request.query_params.get("status")
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page if page is not None else queryset, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)

    def retrieve(self, request, pk=None):
        booking = get_object_or_404(self.get_queryset(), id=pk)
        return Response(self.get_serializer(booking).data)

    def create(self, request):
        if request.user.role != UserRole.CLIENT:
            return Response(
                {"detail": "Only registered Clients can submit function bookings."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = FunctionBookingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = create_booking(
            client_user=request.user,
            validated_data=serializer.validated_data,
            ip_address=get_client_ip(request),
        )
        return Response(ClientBookingSerializer(booking).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], permission_classes=[IsCaterer], url_path="review")
    def review(self, request, pk=None):
        """Caterer-only decision endpoint: APPROVE, REJECT, or REQUEST_MODIFICATION."""
        booking = get_object_or_404(FunctionBooking, id=pk)
        serializer = BookingReviewActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = review_booking(
            booking=booking,
            caterer_user=request.user,
            action=serializer.validated_data["action"],
            remarks=serializer.validated_data.get("remarks", ""),
            ip_address=get_client_ip(request),
        )
        return Response(CatererBookingSerializer(updated).data)

    @action(detail=True, methods=["put", "patch"], permission_classes=[IsClient], url_path="resubmit")
    def resubmit(self, request, pk=None):
        """Client endpoint to revise and resubmit a booking after modification request."""
        booking = get_object_or_404(FunctionBooking, id=pk, client=request.user)
        serializer = FunctionBookingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = resubmit_booking(
            booking=booking,
            client_user=request.user,
            validated_data=serializer.validated_data,
        )
        return Response(ClientBookingSerializer(updated).data)
