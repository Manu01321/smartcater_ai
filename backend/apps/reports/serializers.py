"""Serializers for payments, post-event reviews, and immutable audit logs."""

from rest_framework import serializers

from apps.common.models import AuditLog
from apps.reports.models import Payment, Review


class PaymentSerializer(serializers.ModelSerializer):
    booking_reference = serializers.CharField(source="booking.booking_reference", read_only=True)
    payer_email = serializers.EmailField(source="payer.email", read_only=True)

    class Meta:
        model = Payment
        fields = [
            "id",
            "booking",
            "booking_reference",
            "payer",
            "payer_email",
            "amount",
            "payment_type",
            "status",
            "transaction_reference",
            "paid_at",
            "notes",
            "created_at",
        ]
        read_only_fields = ["id", "booking_reference", "payer", "payer_email", "created_at"]


class ReviewSerializer(serializers.ModelSerializer):
    booking_reference = serializers.CharField(source="booking.booking_reference", read_only=True)
    client_name = serializers.CharField(source="client.full_name", read_only=True)

    class Meta:
        model = Review
        fields = [
            "id",
            "booking",
            "booking_reference",
            "client_name",
            "overall_rating",
            "head_chef_rating",
            "supplier_rating",
            "comment",
            "created_at",
        ]
        read_only_fields = ["id", "booking_reference", "client_name", "created_at"]


class AuditLogSerializer(serializers.ModelSerializer):
    actor_email = serializers.EmailField(source="actor.email", read_only=True)

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "actor",
            "actor_email",
            "action",
            "target_model",
            "target_id",
            "before_state",
            "after_state",
            "ip_address",
            "created_at",
        ]
        read_only_fields = fields
