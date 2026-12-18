"""Shared geographic, IP extraction, and audit logging helpers."""

import math
from decimal import Decimal

from apps.common.models import AuditLog


def haversine_distance_km(
    lat1: float | Decimal | None,
    lon1: float | Decimal | None,
    lat2: float | Decimal | None,
    lon2: float | Decimal | None,
) -> float | None:
    """Return great-circle distance in kilometers between two GPS coordinates."""
    if None in (lat1, lon1, lat2, lon2):
        return None

    earth_radius_km = 6371.0
    phi1 = math.radians(float(lat1))
    phi2 = math.radians(float(lat2))
    d_phi = math.radians(float(lat2) - float(lat1))
    d_lambda = math.radians(float(lon2) - float(lon1))

    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(earth_radius_km * c, 2)


def get_client_ip(request) -> str | None:
    """Extract client IP address safely when request context is available."""
    if request is None:
        return None
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_audit_event(
    *,
    actor,
    action: str,
    target_model: str,
    target_id: str,
    before_state: dict | None = None,
    after_state: dict | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    """Persist an immutable AuditLog entry for security-sensitive operations."""
    return AuditLog.objects.create(
        actor=actor,
        action=action,
        target_model=target_model,
        target_id=str(target_id),
        before_state=before_state or {},
        after_state=after_state or {},
        ip_address=ip_address,
    )
