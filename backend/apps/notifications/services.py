"""Service layer for creating and dispatching persistent + real-time WebSocket notifications."""

from django.contrib.auth import get_user_model

from apps.accounts.models import UserRole
from apps.notifications.models import Notification, NotificationType
from apps.tracking.broadcast import broadcast_to_group

User = get_user_model()


def _serialize_notification(notif: Notification) -> dict:
    return {
        "id": str(notif.id),
        "booking": str(notif.booking_id) if notif.booking_id else None,
        "booking_reference": notif.booking.booking_reference if notif.booking_id else None,
        "notification_type": notif.notification_type,
        "title": notif.title,
        "message": notif.message,
        "is_read": notif.is_read,
        "created_at": notif.created_at.isoformat(),
    }


def create_notification(
    *,
    recipient,
    title: str,
    message: str,
    notification_type: str = NotificationType.SYSTEM_ALERT,
    booking=None,
) -> Notification:
    """Create a persistent notification record and push over WebSockets."""
    notif = Notification.objects.create(
        recipient=recipient,
        booking=booking,
        notification_type=notification_type,
        title=title,
        message=message,
    )
    broadcast_to_group(f"user_{recipient.id}", "new_notification", _serialize_notification(notif))
    return notif


def notify_caterers(
    *,
    title: str,
    message: str,
    notification_type: str = NotificationType.SYSTEM_ALERT,
    booking=None,
) -> list[Notification]:
    """Notify all active Caterer (Super Admin) users in DB and via WebSockets."""
    caterers = list(User.objects.filter(role=UserRole.CATERER, is_active=True))
    notifications = [
        Notification(
            recipient=caterer,
            booking=booking,
            notification_type=notification_type,
            title=title,
            message=message,
        )
        for caterer in caterers
    ]
    created = Notification.objects.bulk_create(notifications)
    for notif in created:
        broadcast_to_group(f"user_{notif.recipient_id}", "new_notification", _serialize_notification(notif))
    return created
