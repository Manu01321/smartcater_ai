"""ML workforce prediction storage with explainability and actual outcome tracking."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from apps.bookings.models import FunctionBooking
from apps.common.models import TimeStampedUUIDModel


class PredictionSource(models.TextChoices):
    RULE_BASELINE = "RULE_BASELINE", "Rule-Based Baseline"
    ML_MODEL = "ML_MODEL", "Trained Scikit-Learn Model"


class MLWorkforcePrediction(TimeStampedUUIDModel):
    """Stores predicted workforce counts, caterer overrides, explanations, and post-event actuals."""

    booking = models.ForeignKey(
        FunctionBooking,
        on_delete=models.CASCADE,
        related_name="workforce_predictions",
    )
    predicted_head_chefs = models.PositiveSmallIntegerField()
    predicted_assistant_chefs = models.PositiveSmallIntegerField()
    predicted_kitchen_workers = models.PositiveSmallIntegerField()
    predicted_serving_staff = models.PositiveSmallIntegerField()

    # Caterer-approved values (initialized from predicted counts, modifiable by Caterer)
    approved_head_chefs = models.PositiveSmallIntegerField(null=True, blank=True)
    approved_assistant_chefs = models.PositiveSmallIntegerField(null=True, blank=True)
    approved_kitchen_workers = models.PositiveSmallIntegerField(null=True, blank=True)
    approved_serving_staff = models.PositiveSmallIntegerField(null=True, blank=True)

    # Post-event ground truth collected after Stage 11 for future Scikit-learn training
    actual_head_chefs = models.PositiveSmallIntegerField(null=True, blank=True)
    actual_assistant_chefs = models.PositiveSmallIntegerField(null=True, blank=True)
    actual_kitchen_workers = models.PositiveSmallIntegerField(null=True, blank=True)
    actual_serving_staff = models.PositiveSmallIntegerField(null=True, blank=True)

    prediction_source = models.CharField(
        max_length=20,
        choices=PredictionSource.choices,
        default=PredictionSource.RULE_BASELINE,
        db_index=True,
    )
    model_version = models.CharField(max_length=50, default="baseline-v1.0")
    confidence_score = models.DecimalField(
        max_digits=4,
        decimal_places=3,
        default=0.750,
        validators=[MinValueValidator(0), MaxValueValidator(1)],
    )
    feature_snapshot = models.JSONField(default=dict)
    explanation = models.JSONField(default=dict)

    is_approved_by_caterer = models.BooleanField(default=False, db_index=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_predictions",
    )
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ml_workforce_predictions"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(confidence_score__gte=0) & Q(confidence_score__lte=1),
                name="chk_ml_confidence_range",
            ),
        ]
        indexes = [
            models.Index(fields=["booking", "is_approved_by_caterer"], name="idx_ml_booking_approved"),
        ]

    def __str__(self) -> str:
        return f"Prediction({self.booking.booking_reference}, {self.prediction_source})"
