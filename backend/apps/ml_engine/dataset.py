"""Dataset extraction from PostgreSQL/SQLite actuals and explicit historical CSV bootstrapper."""

from pathlib import Path

import numpy as np
import pandas as pd
from django.conf import settings

from apps.bookings.models import FoodCategory, FunctionCategory
from apps.ml_engine.models import MLWorkforcePrediction

ML_ARTIFACTS_DIR = Path(settings.BASE_DIR) / "ml_artifacts"
BOOTSTRAP_CSV_PATH = ML_ARTIFACTS_DIR / "historical_events.csv"

NUMERIC_FEATURES = [
    "expected_guest_count",
    "duration_hours",
    "avg_menu_complexity",
    "menu_item_count",
]
CATEGORICAL_FEATURES = [
    "food_category",
    "function_category",
]
FEATURE_COLUMNS = NUMERIC_FEATURES + CATEGORICAL_FEATURES

TARGET_COLUMNS = [
    "actual_head_chefs",
    "actual_assistant_chefs",
    "actual_kitchen_workers",
    "actual_serving_staff",
]


def load_real_training_dataframe() -> pd.DataFrame:
    """Load verified historical events with logged post-event actual staff counts."""
    qs = MLWorkforcePrediction.objects.filter(
        actual_head_chefs__isnull=False,
        actual_assistant_chefs__isnull=False,
        actual_kitchen_workers__isnull=False,
        actual_serving_staff__isnull=False,
    )

    rows = []
    for pred in qs:
        snap = pred.feature_snapshot or {}
        if not snap:
            continue
        rows.append(
            {
                "expected_guest_count": int(snap.get("expected_guest_count", 100)),
                "duration_hours": float(snap.get("duration_hours", 4.0)),
                "avg_menu_complexity": float(snap.get("avg_menu_complexity", 2.5)),
                "menu_item_count": int(snap.get("menu_item_count", 4)),
                "food_category": str(snap.get("food_category", FoodCategory.MIXED)),
                "function_category": str(snap.get("function_category", FunctionCategory.OTHER)),
                "actual_head_chefs": int(pred.actual_head_chefs),
                "actual_assistant_chefs": int(pred.actual_assistant_chefs),
                "actual_kitchen_workers": int(pred.actual_kitchen_workers),
                "actual_serving_staff": int(pred.actual_serving_staff),
            }
        )

    return pd.DataFrame(rows, columns=FEATURE_COLUMNS + TARGET_COLUMNS)


def generate_bootstrap_historical_csv(
    output_path: Path = BOOTSTRAP_CSV_PATH,
    n_samples: int = 250,
    seed: int = 42,
) -> Path:
    """
    Generate a deterministic, domain-calibrated historical catering dataset CSV
    for initial Scikit-learn training/evaluation before sufficient live events exist.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    food_choices = [FoodCategory.VEG, FoodCategory.NON_VEG, FoodCategory.VEGAN, FoodCategory.MIXED]
    food_probs = [0.35, 0.25, 0.10, 0.30]
    food_mult_map = {
        FoodCategory.VEG: 1.00,
        FoodCategory.VEGAN: 1.05,
        FoodCategory.NON_VEG: 1.15,
        FoodCategory.MIXED: 1.25,
    }

    func_choices = [
        FunctionCategory.WEDDING,
        FunctionCategory.CORPORATE,
        FunctionCategory.BIRTHDAY,
        FunctionCategory.CONFERENCE,
        FunctionCategory.FESTIVAL,
        FunctionCategory.PRIVATE_DINNER,
    ]
    func_service_boost = {
        FunctionCategory.WEDDING: 1.12,
        FunctionCategory.CORPORATE: 0.95,
        FunctionCategory.BIRTHDAY: 0.92,
        FunctionCategory.CONFERENCE: 0.96,
        FunctionCategory.FESTIVAL: 1.08,
        FunctionCategory.PRIVATE_DINNER: 1.05,
    }

    records = []
    for _ in range(n_samples):
        guests = int(rng.integers(30, 850))
        duration = round(float(rng.uniform(2.0, 8.5)), 2)
        complexity = round(float(rng.uniform(1.5, 5.0)), 2)
        menu_count = int(rng.integers(3, 18))
        food_cat = str(rng.choice(food_choices, p=food_probs))
        func_cat = str(rng.choice(func_choices))

        f_mult = food_mult_map[food_cat]
        s_boost = func_service_boost[func_cat]

        head_chefs = max(1, int(round(1 + (1 if guests >= 330 or complexity >= 4.0 else 0) + (1 if guests >= 680 else 0))))
        assistant_chefs = max(
            1,
            int(round((guests / 72.0) * (0.75 + 0.12 * complexity) * f_mult + rng.normal(0, 0.4))),
        )
        kitchen_workers = max(
            2,
            int(round((guests / 52.0) * (0.85 + 0.05 * duration) + rng.normal(0, 0.6))),
        )
        serving_staff = max(
            2,
            int(round((guests / 24.0) * s_boost * (0.90 + 0.04 * max(0.0, duration - 3.0)) + rng.normal(0, 0.8))),
        )

        records.append(
            {
                "expected_guest_count": guests,
                "duration_hours": duration,
                "avg_menu_complexity": complexity,
                "menu_item_count": menu_count,
                "food_category": food_cat,
                "function_category": func_cat,
                "actual_head_chefs": head_chefs,
                "actual_assistant_chefs": assistant_chefs,
                "actual_kitchen_workers": kitchen_workers,
                "actual_serving_staff": serving_staff,
            }
        )

    df = pd.DataFrame(records)
    df.to_csv(output_path, index=False)
    return output_path
