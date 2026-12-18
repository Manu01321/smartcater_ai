"""Shared abstract models and immutable audit logging."""

import uuid

from django.conf import settings
from django.db import models


class TimeStampedUUIDModel(models.Model):
    """Abstract base model providing a non-enumerable UUID primary key and timestamps."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AuditLog(TimeStampedUUIDModel):
    """Immutable audit trail for sensitive actions (approvals, overrides, assignments)."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=100, db_index=True)
    target_model = models.CharField(max_length=100, db_index=True)
    target_id = models.CharField(max_length=64, db_index=True)
    before_state = models.JSONField(default=dict, blank=True)
    after_state = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = "audit_logs"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["target_model", "target_id"], name="idx_audit_target"),
            models.Index(fields=["actor", "created_at"], name="idx_audit_actor_time"),
        ]

    def __str__(self) -> str:
        return f"{self.action} on {self.target_model}({self.target_id})"
