"""Tests for Phase 7: JWT WebSocket authentication, authorization, broadcasts, and map context."""

from datetime import date, time
from decimal import Decimal

from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import UserRole
from apps.bookings.models import BookingStatus, FunctionBooking, FunctionLocation
from apps.tracking.models import EventStage
from apps.tracking.services import record_event_stage
from config.asgi import application

User = get_user_model()


class WebSocketAndGeoTests(TransactionTestCase):
    """Verify ASGI WebSocket JWT auth, role isolation, and real-time stage broadcasts."""

    def setUp(self):
        self.caterer = User.objects.create_superuser(
            email="ws_caterer@smartcater.ai",
            password="StrongPassword123!",
            full_name="WS Caterer",
        )
        self.client_a = User.objects.create_user(
            email="ws_clienta@example.com",
            password="StrongPassword123!",
            full_name="WS Client A",
            role=UserRole.CLIENT,
        )
        self.client_b = User.objects.create_user(
            email="ws_clientb@example.com",
            password="StrongPassword123!",
            full_name="WS Client B",
            role=UserRole.CLIENT,
        )
        self.booking = FunctionBooking.objects.create(
            booking_reference="SC-WS-001",
            client=self.client_a,
            function_name="Live Gala",
            event_date=date(2026, 12, 29),
            start_time=time(18, 0),
            end_time=time(22, 0),
            expected_guest_count=120,
            status=BookingStatus.APPROVED,
        )
        FunctionLocation.objects.create(
            booking=self.booking,
            venue_name="City Hall",
            address_line="1 Main St",
            city="Bengaluru",
            latitude=Decimal("12.971600"),
            longitude=Decimal("77.594600"),
        )

    async def test_websocket_auth_isolation_and_live_stage_broadcast(self):
        token_a = str(AccessToken.for_user(self.client_a))
        token_b = str(AccessToken.for_user(self.client_b))
        origin_headers = [(b"origin", b"http://localhost:5173")]

        # 1. Unauthenticated connection rejected
        unauth_comm = WebsocketCommunicator(
            application,
            f"/ws/bookings/{self.booking.id}/",
            headers=origin_headers,
        )
        connected, _ = await unauth_comm.connect()
        self.assertFalse(connected)

        # 2. Client B cannot connect to Client A's booking WebSocket
        client_b_comm = WebsocketCommunicator(
            application,
            f"/ws/bookings/{self.booking.id}/?token={token_b}",
            headers=origin_headers,
        )
        connected_b, _ = await client_b_comm.connect()
        self.assertFalse(connected_b)

        # 3. Client A connects to booking tracker & notification stream
        booking_comm = WebsocketCommunicator(
            application,
            f"/ws/bookings/{self.booking.id}/?token={token_a}",
            headers=origin_headers,
        )
        notif_comm = WebsocketCommunicator(
            application,
            f"/ws/notifications/?token={token_a}",
            headers=origin_headers,
        )
        connected_a, _ = await booking_comm.connect()
        connected_n, _ = await notif_comm.connect()
        self.assertTrue(connected_a)
        self.assertTrue(connected_n)

        # 4. Recording Stage 1 in sync service pushes live events to both WebSockets
        from asgiref.sync import sync_to_async

        await sync_to_async(record_event_stage)(
            booking=self.booking,
            stage_number=EventStage.BOOKING_SUBMITTED,
            actor=self.client_a,
            notes="Submitted live",
        )

        stage_msg = await booking_comm.receive_json_from()
        self.assertEqual(stage_msg["type"], "stage_updated")
        self.assertEqual(stage_msg["payload"]["stage_number"], 1)

        notif_msg = await notif_comm.receive_json_from()
        self.assertEqual(notif_msg["type"], "new_notification")
        self.assertIn("Booking Submitted", notif_msg["payload"]["title"])

        await booking_comm.disconnect()
        await notif_comm.disconnect()
