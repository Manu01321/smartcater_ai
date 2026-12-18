"""URL routes for 11-stage event progress tracking."""

from django.urls import path

from apps.tracking.views import AdvanceBookingStageView, BookingProgressTimelineView

urlpatterns = [
    path("bookings/<uuid:booking_id>/progress/", BookingProgressTimelineView.as_view(), name="booking-progress"),
    path("bookings/<uuid:booking_id>/advance-stage/", AdvanceBookingStageView.as_view(), name="booking-advance-stage"),
]
