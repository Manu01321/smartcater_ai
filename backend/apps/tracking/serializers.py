"""Serializers for 11-stage event progress tracking."""

from rest_framework import serializers

from apps.tracking.models import EventProgress, EventStage


class EventProgressSerializer(serializers.ModelSerializer):
    updated_by_name = serializers.CharField(source="updated_by.full_name", read_only=True)

    class Meta:
        model = EventProgress
        fields = [
            "id",
            "stage_number",
            "stage_name",
            "updated_by_name",
            "notes",
            "occurred_at",
        ]
        read_only_fields = fields


class AdvanceStageSerializer(serializers.Serializer):
    stage_number = serializers.ChoiceField(choices=EventStage.choices)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
