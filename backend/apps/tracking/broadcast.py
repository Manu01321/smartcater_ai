"""Helpers to broadcast real-time events safely to Django Channels groups."""

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer


def broadcast_to_group(group_name: str, event_type: str, payload: dict) -> None:
    """Send an event payload to a Channels group if a channel layer is configured."""
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return
    async_to_sync(channel_layer.group_send)(
        group_name,
        {"type": event_type, "payload": payload},
    )
