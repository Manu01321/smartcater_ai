"""Tests for Phase 6 ML pipeline: cold-start guard, Scikit-learn training, Joblib inference, and plots."""

from datetime import date, time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import UserRole
from apps.bookings.models import BookingStatus, FoodCategory, FunctionBooking, FunctionCategory
from apps.ml_engine import services as ml_services
from apps.ml_engine import trainer as ml_trainer
from apps.ml_engine.models import PredictionSource
from apps.tracking.models import EventProgress, EventStage

User = get_user_model()


class MLPipelineTests(APITestCase):
    """Verify honest cold-start behavior, training guardrails, Joblib loading, and plot creation."""

    def setUp(self):
        self.caterer = User.objects.create_superuser(
            email="caterer_ml@smartcater.ai",
            password="StrongPassword123!",
            full_name="ML Caterer",
        )
        self.client_user = User.objects.create_user(
            email="client_ml@example.com",
            password="StrongPassword123!",
            full_name="ML Client",
            role=UserRole.CLIENT,
        )
        self.booking = FunctionBooking.objects.create(
            booking_reference="SC-ML-001",
            client=self.client_user,
            function_name="Tech Summit Banquet",
            function_category=FunctionCategory.CORPORATE,
            event_date=date(2026, 12, 30),
            start_time=time(12, 0),
            end_time=time(17, 0),
            expected_guest_count=240,
            food_category=FoodCategory.MIXED,
            status=BookingStatus.APPROVED,
        )
        EventProgress.objects.create(
            booking=self.booking,
            stage_number=EventStage.BOOKING_SUBMITTED,
            stage_name=EventStage.BOOKING_SUBMITTED.label,
            updated_by=self.client_user,
        )
        EventProgress.objects.create(
            booking=self.booking,
            stage_number=EventStage.BOOKING_APPROVED,
            stage_name=EventStage.BOOKING_APPROVED.label,
            updated_by=self.caterer,
        )
        login_res = self.client.post(
            "/api/v1/auth/login/",
            {"email": "caterer_ml@smartcater.ai", "password": "StrongPassword123!"},
            format="json",
        )
        self.token = login_res.data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.token}")

    def test_training_refused_without_sufficient_real_data_unless_bootstrap_allowed(self):
        with TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            with (
                patch.object(ml_trainer, "ML_ARTIFACTS_DIR", tmp),
                patch.object(ml_trainer, "MODEL_PATH", tmp / "workforce_model.joblib"),
                patch.object(ml_trainer, "METADATA_PATH", tmp / "model_metadata.json"),
                patch.object(ml_trainer, "ACTUAL_VS_PRED_PLOT_PATH", tmp / "actual_vs_predicted.png"),
                patch.object(ml_trainer, "FEATURE_IMPORTANCE_PLOT_PATH", tmp / "feature_importance.png"),
                patch.object(ml_services, "MODEL_PATH", tmp / "workforce_model.joblib"),
                patch.object(ml_services, "METADATA_PATH", tmp / "model_metadata.json"),
            ):
                # 1. Cold-start: metrics report RULE_BASELINE and refusing to train without >=30 real events
                metrics_before = self.client.get("/api/v1/ml/metrics/")
                self.assertEqual(metrics_before.status_code, status.HTTP_200_OK)
                self.assertEqual(metrics_before.data["active_mode"], PredictionSource.RULE_BASELINE)
                self.assertFalse(metrics_before.data["model_trained"])

                refuse_res = self.client.post("/api/v1/ml/train/", {"allow_bootstrap": False}, format="json")
                self.assertEqual(refuse_res.status_code, status.HTTP_400_BAD_REQUEST)

                # 2. Explicit bootstrap training succeeds, saves joblib + plots, and reports real metrics
                train_res = self.client.post("/api/v1/ml/train/", {"allow_bootstrap": True}, format="json")
                self.assertEqual(train_res.status_code, status.HTTP_200_OK, train_res.data)
                self.assertGreater(train_res.data["overall_r2"], 0.8)
                self.assertTrue((tmp / "workforce_model.joblib").exists())
                self.assertTrue((tmp / "actual_vs_predicted.png").exists())
                self.assertTrue((tmp / "feature_importance.png").exists())

                # 3. Prediction endpoint now uses trained Scikit-Learn ML_MODEL with explanations
                pred_res = self.client.post(f"/api/v1/ml/bookings/{self.booking.id}/predict/")
                self.assertEqual(pred_res.status_code, status.HTTP_201_CREATED, pred_res.data)
                self.assertEqual(pred_res.data["prediction_source"], PredictionSource.ML_MODEL)
                self.assertGreaterEqual(pred_res.data["predicted_head_chefs"], 1)
                self.assertGreaterEqual(pred_res.data["predicted_serving_staff"], 2)
                self.assertIn("Top model drivers", pred_res.data["explanation"]["factors"][0])

                # 4. Recording actuals after Stage 11 works cleanly
                self.booking.status = BookingStatus.COMPLETED
                self.booking.save()
                act_res = self.client.post(
                    f"/api/v1/ml/bookings/{self.booking.id}/actuals/",
                    {
                        "actual_head_chefs": 1,
                        "actual_assistant_chefs": 4,
                        "actual_kitchen_workers": 5,
                        "actual_serving_staff": 10,
                    },
                    format="json",
                )
                self.assertEqual(act_res.status_code, status.HTTP_200_OK)
                self.assertEqual(act_res.data["actual_serving_staff"], 10)
