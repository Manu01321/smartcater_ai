"""Explainable workforce and ingredient prediction service (Rule Baseline + Scikit-Learn ML)."""

import json
import math
from datetime import datetime
from decimal import Decimal

import joblib
import pandas as pd
from django.db import transaction
from django.utils import timezone

from apps.bookings.models import BookingStatus, FoodCategory, FunctionBooking
from apps.common.exceptions import BusinessRuleError
from apps.common.utils import log_audit_event
from apps.ml_engine.dataset import FEATURE_COLUMNS, load_real_training_dataframe
from apps.ml_engine.models import MLWorkforcePrediction, PredictionSource
from apps.ml_engine.trainer import METADATA_PATH, MIN_TRAINING_ROWS, MODEL_PATH
from apps.procurement.models import IngredientRequirement
from apps.tracking.models import EventStage
from apps.tracking.services import record_event_stage

FOOD_CATEGORY_COMPLEXITY_FACTOR = {
    FoodCategory.VEG: 1.00,
    FoodCategory.VEGAN: 1.05,
    FoodCategory.NON_VEG: 1.15,
    FoodCategory.MIXED: 1.25,
}

BASE_INGREDIENT_RATES_PER_GUEST = [
    ("Basmati Rice & Grains", "Grains", Decimal("0.18"), "kg"),
    ("Fresh Seasonal Vegetables", "Produce", Decimal("0.24"), "kg"),
    ("Dairy & Paneer", "Dairy", Decimal("0.08"), "kg"),
    ("Cooking Oil & Ghee", "Pantry", Decimal("0.03"), "liters"),
    ("Whole & Ground Spices", "Spices", Decimal("0.02"), "kg"),
]


def _compute_duration_hours(booking: FunctionBooking) -> float:
    start_dt = datetime.combine(booking.event_date, booking.start_time)
    end_dt = datetime.combine(booking.event_date, booking.end_time)
    hours = (end_dt - start_dt).total_seconds() / 3600.0
    return round(max(1.0, hours), 2)


def _compute_average_complexity(booking: FunctionBooking) -> float:
    menus = booking.booking_menus.select_related("menu_item").all()
    if not menus:
        return 2.5
    scores = [entry.menu_item.complexity_score for entry in menus]
    return round(sum(scores) / len(scores), 2)


def _load_model_metadata() -> dict | None:
    if not METADATA_PATH.exists():
        return None
    try:
        return json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _predict_with_rule_baseline(feature_snapshot: dict) -> dict:
    guests = feature_snapshot["expected_guest_count"]
    duration_hours = feature_snapshot["duration_hours"]
    avg_complexity = feature_snapshot["avg_menu_complexity"]
    food_category = feature_snapshot["food_category"]
    food_multiplier = FOOD_CATEGORY_COMPLEXITY_FACTOR.get(food_category, 1.1)

    head_chefs = 1 + (1 if guests >= 350 or avg_complexity >= 4.0 else 0)
    assistant_chefs = max(1, math.ceil((guests / 75.0) * (0.75 + 0.12 * avg_complexity) * food_multiplier))
    kitchen_workers = max(2, math.ceil((guests / 55.0) * (0.85 + 0.05 * duration_hours)))
    serving_staff = max(2, math.ceil((guests / 25.0) * (0.90 + 0.04 * max(0.0, duration_hours - 3.0))))

    explanation = {
        "method": "Deterministic domain-calibrated rule baseline (active when no trained ML model is loaded).",
        "factors": [
            f"Guest count ({guests}) sets baseline kitchen and serving ratios.",
            f"Menu complexity ({avg_complexity}/5.0) and food category ({food_category}, x{food_multiplier}) scale chef count.",
            f"Event duration ({duration_hours} hrs) adjusts prep support and serving shift coverage.",
        ],
        "breakdown": {
            "head_chefs": f"{head_chefs} (1 lead + extra lead for >=350 guests or complexity >=4.0)",
            "assistant_chefs": f"{assistant_chefs} (~1 per 75 guests adjusted for complexity & cuisine)",
            "kitchen_workers": f"{kitchen_workers} (~1 per 55 guests adjusted for event duration)",
            "serving_staff": f"{serving_staff} (~1 per 25 guests adjusted for service hours)",
        },
    }

    return {
        "head_chefs": head_chefs,
        "assistant_chefs": assistant_chefs,
        "kitchen_workers": kitchen_workers,
        "serving_staff": serving_staff,
        "source": PredictionSource.RULE_BASELINE,
        "model_version": "baseline-v1.0",
        "confidence_score": Decimal("0.780"),
        "explanation": explanation,
    }


def _predict_with_trained_model(feature_snapshot: dict) -> dict | None:
    if not MODEL_PATH.exists():
        return None

    metadata = _load_model_metadata() or {}
    try:
        pipeline = joblib.load(MODEL_PATH)
        df_input = pd.DataFrame([{col: feature_snapshot[col] for col in FEATURE_COLUMNS}])
        preds = pipeline.predict(df_input)[0]
    except Exception:
        return None

    head_chefs = max(1, int(round(float(preds[0]))))
    assistant_chefs = max(1, int(round(float(preds[1]))))
    kitchen_workers = max(2, int(round(float(preds[2]))))
    serving_staff = max(2, int(round(float(preds[3]))))

    top_features = list((metadata.get("feature_importances") or {}).items())[:3]
    top_feat_text = (
        ", ".join(f"{name} ({round(score * 100, 1)}%)" for name, score in top_features)
        if top_features
        else "expected_guest_count, duration_hours, avg_menu_complexity"
    )
    val_r2 = max(0.50, min(0.99, float(metadata.get("overall_r2", 0.85))))

    explanation = {
        "method": f"Supervised RandomForest Multi-Output Regressor trained on {metadata.get('dataset_source', 'historical data')}.",
        "factors": [
            f"Top model drivers: {top_feat_text}.",
            f"Input event profile: {feature_snapshot['expected_guest_count']} guests, {feature_snapshot['duration_hours']} hrs, complexity {feature_snapshot['avg_menu_complexity']}/5.",
            f"Holdout evaluation metrics: MAE={metadata.get('overall_mae', 'N/A')} staff, R2={metadata.get('overall_r2', 'N/A')}.",
        ],
        "breakdown": {
            "head_chefs": f"{head_chefs} (ML predicted: {round(float(preds[0]), 2)})",
            "assistant_chefs": f"{assistant_chefs} (ML predicted: {round(float(preds[1]), 2)})",
            "kitchen_workers": f"{kitchen_workers} (ML predicted: {round(float(preds[2]), 2)})",
            "serving_staff": f"{serving_staff} (ML predicted: {round(float(preds[3]), 2)})",
        },
    }

    return {
        "head_chefs": head_chefs,
        "assistant_chefs": assistant_chefs,
        "kitchen_workers": kitchen_workers,
        "serving_staff": serving_staff,
        "source": PredictionSource.ML_MODEL,
        "model_version": metadata.get("model_version", "rf-multi-v1"),
        "confidence_score": Decimal(f"{val_r2:.3f}"),
        "explanation": explanation,
    }


@transaction.atomic
def generate_workforce_and_ingredient_prediction(
    *,
    booking: FunctionBooking,
    actor,
) -> MLWorkforcePrediction:
    """
    Generate explainable workforce & ingredient predictions.
    Uses trained Scikit-learn model when available; otherwise uses the rule baseline.
    """
    if booking.status != BookingStatus.APPROVED:
        raise BusinessRuleError("ML prediction can only run after the Caterer approves the booking.")

    guests = booking.expected_guest_count
    duration_hours = _compute_duration_hours(booking)
    avg_complexity = _compute_average_complexity(booking)

    feature_snapshot = {
        "expected_guest_count": guests,
        "duration_hours": duration_hours,
        "avg_menu_complexity": avg_complexity,
        "food_category": booking.food_category,
        "function_category": booking.function_category,
        "menu_item_count": booking.booking_menus.count(),
    }

    result = _predict_with_trained_model(feature_snapshot) or _predict_with_rule_baseline(feature_snapshot)

    prediction = MLWorkforcePrediction.objects.create(
        booking=booking,
        predicted_head_chefs=result["head_chefs"],
        predicted_assistant_chefs=result["assistant_chefs"],
        predicted_kitchen_workers=result["kitchen_workers"],
        predicted_serving_staff=result["serving_staff"],
        approved_head_chefs=result["head_chefs"],
        approved_assistant_chefs=result["assistant_chefs"],
        approved_kitchen_workers=result["kitchen_workers"],
        approved_serving_staff=result["serving_staff"],
        prediction_source=result["source"],
        model_version=result["model_version"],
        confidence_score=result["confidence_score"],
        feature_snapshot=feature_snapshot,
        explanation=result["explanation"],
    )

    complexity_scale = Decimal(str(round(0.85 + 0.08 * avg_complexity, 2)))
    for name, category, per_guest_rate, unit in BASE_INGREDIENT_RATES_PER_GUEST:
        qty = (Decimal(guests) * per_guest_rate * complexity_scale).quantize(Decimal("0.01"))
        IngredientRequirement.objects.update_or_create(
            booking=booking,
            ingredient_name=name,
            unit=unit,
            defaults={
                "category": category,
                "predicted_quantity": qty,
                "approved_quantity": qty,
                "notes": f"Calculated for {guests} guests (complexity factor {complexity_scale}).",
            },
        )

    if booking.food_category in {FoodCategory.NON_VEG, FoodCategory.MIXED}:
        protein_rate = Decimal("0.20") if booking.food_category == FoodCategory.NON_VEG else Decimal("0.14")
        protein_qty = (Decimal(guests) * protein_rate).quantize(Decimal("0.01"))
        IngredientRequirement.objects.update_or_create(
            booking=booking,
            ingredient_name="Poultry / Meat Selection",
            unit="kg",
            defaults={
                "category": "Protein",
                "predicted_quantity": protein_qty,
                "approved_quantity": protein_qty,
                "notes": f"Added for {booking.food_category} menu.",
            },
        )

    record_event_stage(
        booking=booking,
        stage_number=EventStage.ML_PREDICTION_COMPLETED,
        actor=actor,
        notes=f"Workforce prediction generated ({result['source']} / {result['model_version']}).",
    )

    log_audit_event(
        actor=actor,
        action="ML_PREDICTION_GENERATED",
        target_model="MLWorkforcePrediction",
        target_id=str(prediction.id),
        after_state={
            "source": result["source"],
            "model_version": result["model_version"],
            "head_chefs": result["head_chefs"],
            "assistant_chefs": result["assistant_chefs"],
            "kitchen_workers": result["kitchen_workers"],
            "serving_staff": result["serving_staff"],
        },
    )
    return prediction


@transaction.atomic
def approve_or_override_prediction(
    *,
    prediction: MLWorkforcePrediction,
    actor,
    approved_head_chefs: int,
    approved_assistant_chefs: int,
    approved_kitchen_workers: int,
    approved_serving_staff: int,
) -> MLWorkforcePrediction:
    """Allow Caterer to confirm or adjust final approved workforce numbers."""
    before = {
        "approved_head_chefs": prediction.approved_head_chefs,
        "approved_assistant_chefs": prediction.approved_assistant_chefs,
        "approved_kitchen_workers": prediction.approved_kitchen_workers,
        "approved_serving_staff": prediction.approved_serving_staff,
    }
    prediction.approved_head_chefs = approved_head_chefs
    prediction.approved_assistant_chefs = approved_assistant_chefs
    prediction.approved_kitchen_workers = approved_kitchen_workers
    prediction.approved_serving_staff = approved_serving_staff
    prediction.is_approved_by_caterer = True
    prediction.approved_by = actor
    prediction.approved_at = timezone.now()
    prediction.save()

    after = {
        "approved_head_chefs": approved_head_chefs,
        "approved_assistant_chefs": approved_assistant_chefs,
        "approved_kitchen_workers": approved_kitchen_workers,
        "approved_serving_staff": approved_serving_staff,
    }
    log_audit_event(
        actor=actor,
        action="ML_PREDICTION_APPROVED",
        target_model="MLWorkforcePrediction",
        target_id=str(prediction.id),
        before_state=before,
        after_state=after,
    )
    return prediction


@transaction.atomic
def record_actual_workforce(
    *,
    prediction: MLWorkforcePrediction,
    actor,
    actual_head_chefs: int,
    actual_assistant_chefs: int,
    actual_kitchen_workers: int,
    actual_serving_staff: int,
) -> MLWorkforcePrediction:
    """Log post-event actual staff counts to continuously build real ML training data."""
    if prediction.booking.status != BookingStatus.COMPLETED:
        raise BusinessRuleError("Actual workforce counts should be logged after Stage 11 (Function Completed).")

    prediction.actual_head_chefs = actual_head_chefs
    prediction.actual_assistant_chefs = actual_assistant_chefs
    prediction.actual_kitchen_workers = actual_kitchen_workers
    prediction.actual_serving_staff = actual_serving_staff
    prediction.save(
        update_fields=[
            "actual_head_chefs",
            "actual_assistant_chefs",
            "actual_kitchen_workers",
            "actual_serving_staff",
            "updated_at",
        ]
    )
    log_audit_event(
        actor=actor,
        action="ML_ACTUALS_RECORDED",
        target_model="MLWorkforcePrediction",
        target_id=str(prediction.id),
        after_state={
            "actual_head_chefs": actual_head_chefs,
            "actual_assistant_chefs": actual_assistant_chefs,
            "actual_kitchen_workers": actual_kitchen_workers,
            "actual_serving_staff": actual_serving_staff,
        },
    )
    return prediction


def get_ml_system_metrics() -> dict:
    """Return active ML mode, verified DB sample count, and latest evaluation metadata."""
    real_rows = len(load_real_training_dataframe())
    metadata = _load_model_metadata()
    model_ready = MODEL_PATH.exists() and metadata is not None
    return {
        "active_mode": PredictionSource.ML_MODEL if model_ready else PredictionSource.RULE_BASELINE,
        "model_trained": model_ready,
        "real_verified_events": real_rows,
        "min_real_events_for_auto_training": MIN_TRAINING_ROWS,
        "metadata": metadata,
    }
