"""URL routes for ML workforce predictions, model training, and evaluation metrics."""

from django.urls import path

from apps.ml_engine.views import (
    ApproveBookingPredictionView,
    GeneratePredictionView,
    LatestBookingPredictionView,
    MLMetricsView,
    RecordActualWorkforceView,
    TrainMLModelView,
)

urlpatterns = [
    path("bookings/<uuid:booking_id>/predict/", GeneratePredictionView.as_view(), name="ml-predict"),
    path("bookings/<uuid:booking_id>/prediction/", LatestBookingPredictionView.as_view(), name="ml-prediction-detail"),
    path("bookings/<uuid:booking_id>/prediction/approve/", ApproveBookingPredictionView.as_view(), name="ml-prediction-approve"),
    path("bookings/<uuid:booking_id>/actuals/", RecordActualWorkforceView.as_view(), name="ml-record-actuals"),
    path("train/", TrainMLModelView.as_view(), name="ml-train"),
    path("metrics/", MLMetricsView.as_view(), name="ml-metrics"),
]
