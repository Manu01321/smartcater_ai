"""WebSocket URL patterns for real-time booking progress and personal notifications."""

from django.urls import path

from apps.tracking.consumers import BookingTrackerConsumer, NotificationConsumer

websocket_urlpatterns = [
    path("ws/bookings/<uuid:booking_id>/", BookingTrackerConsumer.as_asgi()),
    path("ws/notifications/", NotificationConsumer.as_asgi()),
]
