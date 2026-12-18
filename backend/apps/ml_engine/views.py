"""Caterer-only API endpoints for triggering, training, evaluating, and auditing ML models."""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsCaterer
from apps.bookings.models import FunctionBooking
from apps.ml_engine.models import MLWorkforcePrediction
from apps.ml_engine.serializers import (
    ApprovePredictionSerializer,
    MLWorkforcePredictionSerializer,
    RecordActualWorkforceSerializer,
    TrainModelInputSerializer,
)
from apps.ml_engine.services import (
    approve_or_override_prediction,
    generate_workforce_and_ingredient_prediction,
    get_ml_system_metrics,
    record_actual_workforce,
)
from apps.ml_engine.trainer import train_and_evaluate_model


class GeneratePredictionView(APIView):
    """Trigger ML workforce & ingredient prediction for an approved booking."""

    permission_classes = [IsCaterer]
    throttle_scope = "ml_predict"

    def post(self, request, booking_id):
        booking = get_object_or_404(FunctionBooking, id=booking_id)
        prediction = generate_workforce_and_ingredient_prediction(
            booking=booking,
            actor=request.user,
        )
        return Response(MLWorkforcePredictionSerializer(prediction).data, status=status.HTTP_201_CREATED)


class LatestBookingPredictionView(APIView):
    """Retrieve the latest workforce prediction for a booking."""

    permission_classes = [IsCaterer]

    def get(self, request, booking_id):
        booking = get_object_or_404(FunctionBooking, id=booking_id)
        prediction = MLWorkforcePrediction.objects.filter(booking=booking).first()
        if not prediction:
            return Response({"detail": "No prediction found for this booking."}, status=status.HTTP_404_NOT_FOUND)
        return Response(MLWorkforcePredictionSerializer(prediction).data)


class ApproveBookingPredictionView(APIView):
    """Confirm or override predicted workforce counts."""

    permission_classes = [IsCaterer]

    def post(self, request, booking_id):
        booking = get_object_or_404(FunctionBooking, id=booking_id)
        prediction = MLWorkforcePrediction.objects.filter(booking=booking).first()
        if not prediction:
            return Response({"detail": "No prediction found to approve."}, status=status.HTTP_404_NOT_FOUND)

        serializer = ApprovePredictionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = approve_or_override_prediction(
            prediction=prediction,
            actor=request.user,
            **serializer.validated_data,
        )
        return Response(MLWorkforcePredictionSerializer(updated).data)


class RecordActualWorkforceView(APIView):
    """Log actual post-event workforce counts after Stage 11 for future ML training."""

    permission_classes = [IsCaterer]

    def post(self, request, booking_id):
        booking = get_object_or_404(FunctionBooking, id=booking_id)
        prediction = MLWorkforcePrediction.objects.filter(booking=booking).first()
        if not prediction:
            return Response({"detail": "No prediction record found for this booking."}, status=status.HTTP_404_NOT_FOUND)

        serializer = RecordActualWorkforceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = record_actual_workforce(
            prediction=prediction,
            actor=request.user,
            **serializer.validated_data,
        )
        return Response(MLWorkforcePredictionSerializer(updated).data)


class TrainMLModelView(APIView):
    """Train and evaluate the Scikit-learn multi-output model and save Joblib + Matplotlib artifacts."""

    permission_classes = [IsCaterer]

    def post(self, request):
        serializer = TrainModelInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        metadata = train_and_evaluate_model(allow_bootstrap=serializer.validated_data["allow_bootstrap"])
        return Response(metadata, status=status.HTTP_200_OK)


class MLMetricsView(APIView):
    """Inspect active ML mode, verified DB record count, and holdout evaluation metrics."""

    permission_classes = [IsCaterer]

    def get(self, request):
        return Response(get_ml_system_metrics())
