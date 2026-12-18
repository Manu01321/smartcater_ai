"""Serializers for workforce recommendations, assignments, and consent-gated chef GPS."""

from rest_framework import serializers

from apps.workforce.models import ChefAssignment, SupplierAssignment


class ChefAssignmentSerializer(serializers.ModelSerializer):
    head_chef_name = serializers.CharField(source="head_chef.user.full_name", read_only=True)
    booking_reference = serializers.CharField(source="booking.booking_reference", read_only=True)
    function_name = serializers.CharField(source="booking.function_name", read_only=True)
    event_date = serializers.DateField(source="booking.event_date", read_only=True)

    class Meta:
        model = ChefAssignment
        fields = [
            "id",
            "booking",
            "booking_reference",
            "function_name",
            "event_date",
            "head_chef",
            "head_chef_name",
            "recommendation_score",
            "recommendation_reason",
            "status",
            "response_note",
            "responded_at",
            "is_location_sharing_enabled",
            "current_latitude",
            "current_longitude",
            "location_updated_at",
            "created_at",
        ]
        read_only_fields = fields


class SupplierAssignmentSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.business_name", read_only=True)
    booking_reference = serializers.CharField(source="booking.booking_reference", read_only=True)
    function_name = serializers.CharField(source="booking.function_name", read_only=True)
    event_date = serializers.DateField(source="booking.event_date", read_only=True)

    class Meta:
        model = SupplierAssignment
        fields = [
            "id",
            "booking",
            "booking_reference",
            "function_name",
            "event_date",
            "supplier",
            "supplier_name",
            "recommendation_score",
            "recommendation_reason",
            "status",
            "response_note",
            "responded_at",
            "created_at",
        ]
        read_only_fields = fields


class AssignChefInputSerializer(serializers.Serializer):
    booking_id = serializers.UUIDField()
    head_chef_id = serializers.UUIDField()
    recommendation_score = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, default=0)
    recommendation_reason = serializers.JSONField(required=False, default=dict)


class AssignSupplierInputSerializer(serializers.Serializer):
    booking_id = serializers.UUIDField()
    supplier_id = serializers.UUIDField()
    recommendation_score = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, default=0)
    recommendation_reason = serializers.JSONField(required=False, default=dict)


class AssignmentResponseInputSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=["ACCEPT", "REJECT"])
    note = serializers.CharField(required=False, allow_blank=True, default="")


class ChefLocationUpdateSerializer(serializers.Serializer):
    is_location_sharing_enabled = serializers.BooleanField()
    current_latitude = serializers.DecimalField(max_digits=9, decimal_places=6, required=False, allow_null=True)
    current_longitude = serializers.DecimalField(max_digits=9, decimal_places=6, required=False, allow_null=True)
