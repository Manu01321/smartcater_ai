"""Serializers for ML workforce predictions, training requests, and actual outcome logging."""

from rest_framework import serializers

from apps.ml_engine.models import MLWorkforcePrediction


class MLWorkforcePredictionSerializer(serializers.ModelSerializer):
    class Meta:
        model = MLWorkforcePrediction
        fields = [
            "id",
            "booking",
            "predicted_head_chefs",
            "predicted_assistant_chefs",
            "predicted_kitchen_workers",
            "predicted_serving_staff",
            "approved_head_chefs",
            "approved_assistant_chefs",
            "approved_kitchen_workers",
            "approved_serving_staff",
            "actual_head_chefs",
            "actual_assistant_chefs",
            "actual_kitchen_workers",
            "actual_serving_staff",
            "prediction_source",
            "model_version",
            "confidence_score",
            "feature_snapshot",
            "explanation",
            "is_approved_by_caterer",
            "approved_at",
            "created_at",
        ]
        read_only_fields = fields


class ApprovePredictionSerializer(serializers.Serializer):
    approved_head_chefs = serializers.IntegerField(min_value=1, max_value=20)
    approved_assistant_chefs = serializers.IntegerField(min_value=0, max_value=100)
    approved_kitchen_workers = serializers.IntegerField(min_value=0, max_value=200)
    approved_serving_staff = serializers.IntegerField(min_value=0, max_value=500)


class RecordActualWorkforceSerializer(serializers.Serializer):
    actual_head_chefs = serializers.IntegerField(min_value=1, max_value=20)
    actual_assistant_chefs = serializers.IntegerField(min_value=0, max_value=100)
    actual_kitchen_workers = serializers.IntegerField(min_value=0, max_value=200)
    actual_serving_staff = serializers.IntegerField(min_value=0, max_value=500)


class TrainModelInputSerializer(serializers.Serializer):
    allow_bootstrap = serializers.BooleanField(default=False)
