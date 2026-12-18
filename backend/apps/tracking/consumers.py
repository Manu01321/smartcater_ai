"""Authorized WebSocket consumers for 11-stage event tracking, GPS updates, and notifications."""

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from apps.accounts.models import UserRole
from apps.bookings.models import FunctionBooking


@database_sync_to_async
def _user_authorized_for_booking(user, booking_id: str) -> bool:
    if not user or not user.is_authenticated:
        return False
    try:
        booking = FunctionBooking.objects.get(id=booking_id)
    except (FunctionBooking.DoesNotExist, ValueError):
        return False

    if user.role == UserRole.CATERER:
        return True
    if user.role == UserRole.CLIENT and booking.client_id == user.id:
        return True
    if user.role == UserRole.HEAD_CHEF:
        return booking.chef_assignments.filter(head_chef__user=user).exists()
    if user.role == UserRole.SUPPLIER:
        return booking.supplier_assignments.filter(supplier__user=user).exists()
    return False


class BookingTrackerConsumer(AsyncJsonWebsocketConsumer):
    """Streams stage updates and privacy-gated GPS location events for a specific booking."""

    async def connect(self):
        self.booking_id = str(self.scope["url_route"]["kwargs"]["booking_id"])
        user = self.scope.get("user")
        if not await _user_authorized_for_booking(user, self.booking_id):
            await self.close(code=4003)
            return

        self.group_name = f"booking_{self.booking_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def stage_updated(self, event):
        await self.send_json({"type": "stage_updated", "payload": event["payload"]})

    async def delivery_location_updated(self, event):
        await self.send_json({"type": "delivery_location_updated", "payload": event["payload"]})

    async def chef_location_updated(self, event):
        await self.send_json({"type": "chef_location_updated", "payload": event["payload"]})


class NotificationConsumer(AsyncJsonWebsocketConsumer):
    """Streams personal in-app notifications strictly to the authenticated user's channel group."""

    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4001)
            return

        self.group_name = f"user_{user.id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def new_notification(self, event):
        await self.send_json({"type": "new_notification", "payload": event["payload"]})
