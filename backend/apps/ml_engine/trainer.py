"""Scikit-learn multi-output model training, evaluation metrics, and Matplotlib diagnostic plots."""

import json
from datetime import datetime, timezone

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import train_test_split
from sklearn.multioutput import MultiOutputRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from apps.common.exceptions import BusinessRuleError
from apps.ml_engine.dataset import (
    BOOTSTRAP_CSV_PATH,
    CATEGORICAL_FEATURES,
    FEATURE_COLUMNS,
    ML_ARTIFACTS_DIR,
    NUMERIC_FEATURES,
    TARGET_COLUMNS,
    generate_bootstrap_historical_csv,
    load_real_training_dataframe,
)

MODEL_PATH = ML_ARTIFACTS_DIR / "workforce_model.joblib"
METADATA_PATH = ML_ARTIFACTS_DIR / "model_metadata.json"
ACTUAL_VS_PRED_PLOT_PATH = ML_ARTIFACTS_DIR / "actual_vs_predicted.png"
FEATURE_IMPORTANCE_PLOT_PATH = ML_ARTIFACTS_DIR / "feature_importance.png"

MIN_TRAINING_ROWS = 30


def _save_diagnostic_plots(
    y_test: pd.DataFrame,
    y_pred: np.ndarray,
    feature_importances: dict[str, float],
) -> None:
    """Save Actual-vs-Predicted scatter plots and Feature Importance bar chart via Matplotlib."""
    ML_ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Actual vs Predicted (2x2 subplots for the 4 workforce outputs)
    fig, axes = plt.subplots(2, 2, figsize=(10, 8))
    labels = ["Head Chefs", "Assistant Chefs", "Kitchen Workers", "Serving Staff"]
    for idx, ax in enumerate(axes.flat):
        actual = y_test.iloc[:, idx].values
        pred = y_pred[:, idx]
        ax.scatter(actual, pred, alpha=0.65, color="#4f46e5", edgecolors="white", linewidth=0.5)
        lims = [min(actual.min(), pred.min()), max(actual.max(), pred.max())]
        ax.plot(lims, lims, "--", color="#10b981", linewidth=1.2)
        ax.set_title(labels[idx], fontsize=10, fontweight="bold")
        ax.set_xlabel("Actual Staff")
        ax.set_ylabel("Predicted Staff")
        ax.grid(alpha=0.25)

    fig.suptitle("SMARTCATER AI — Actual vs Predicted Workforce", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(ACTUAL_VS_PRED_PLOT_PATH, dpi=140)
    plt.close(fig)

    # 2. Top Feature Importances
    sorted_feats = sorted(feature_importances.items(), key=lambda kv: kv[1], reverse=True)[:10]
    names = [k for k, _ in sorted_feats][::-1]
    scores = [v for _, v in sorted_feats][::-1]

    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh(names, scores, color="#4f46e5")
    ax.set_xlabel("Relative Importance")
    ax.set_title("Top Workforce Prediction Features", fontsize=11, fontweight="bold")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FEATURE_IMPORTANCE_PLOT_PATH, dpi=140)
    plt.close(fig)


def train_and_evaluate_model(*, allow_bootstrap: bool = False) -> dict:
    """
    Train and evaluate a Scikit-learn RandomForest MultiOutputRegressor.
    Refuses to train on insufficient real data unless allow_bootstrap=True is explicitly requested.
    """
    real_df = load_real_training_dataframe()
    real_count = len(real_df)

    if real_count >= MIN_TRAINING_ROWS:
        df = real_df
        dataset_source = "real_historical_events"
    elif allow_bootstrap:
        if not BOOTSTRAP_CSV_PATH.exists():
            generate_bootstrap_historical_csv(BOOTSTRAP_CSV_PATH)
        bootstrap_df = pd.read_csv(BOOTSTRAP_CSV_PATH)
        df = pd.concat([bootstrap_df, real_df], ignore_index=True) if real_count > 0 else bootstrap_df
        dataset_source = "bootstrap_plus_real" if real_count > 0 else "bootstrap_historical_csv"
    else:
        raise BusinessRuleError(
            f"Insufficient verified historical events ({real_count}/{MIN_TRAINING_ROWS} required). "
            "Continue using the Rule-Based Baseline until more events complete, or pass allow_bootstrap=true for initial training."
        )

    X = df[FEATURE_COLUMNS]
    y = df[TARGET_COLUMNS]

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), NUMERIC_FEATURES),
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
        ]
    )

    pipeline = Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            (
                "regressor",
                MultiOutputRegressor(
                    RandomForestRegressor(
                        n_estimators=120,
                        max_depth=12,
                        random_state=42,
                        n_jobs=-1,
                    )
                ),
            ),
        ]
    )

    pipeline.fit(X_train, y_train)
    y_pred = pipeline.predict(X_test)

    per_target_metrics = {}
    mae_list, rmse_list, r2_list = [], [], []
    for idx, target in enumerate(TARGET_COLUMNS):
        y_true_col = y_test.iloc[:, idx]
        y_pred_col = y_pred[:, idx]
        mae = float(round(mean_absolute_error(y_true_col, y_pred_col), 3))
        rmse = float(round(root_mean_squared_error(y_true_col, y_pred_col), 3))
        r2 = float(round(r2_score(y_true_col, y_pred_col), 3))
        per_target_metrics[target] = {"mae": mae, "rmse": rmse, "r2": r2}
        mae_list.append(mae)
        rmse_list.append(rmse)
        r2_list.append(r2)

    feature_names = list(pipeline.named_steps["preprocessor"].get_feature_names_out())
    estimators = pipeline.named_steps["regressor"].estimators_
    avg_importances = np.mean([est.feature_importances_ for est in estimators], axis=0)
    feature_importance_map = {
        name.replace("num__", "").replace("cat__", ""): round(float(score), 4)
        for name, score in zip(feature_names, avg_importances)
    }

    ML_ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipeline, MODEL_PATH)
    _save_diagnostic_plots(y_test, y_pred, feature_importance_map)

    version = f"rf-multi-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    metadata = {
        "model_version": version,
        "dataset_source": dataset_source,
        "real_event_rows": real_count,
        "total_training_rows": len(X_train),
        "total_test_rows": len(X_test),
        "overall_mae": round(float(np.mean(mae_list)), 3),
        "overall_rmse": round(float(np.mean(rmse_list)), 3),
        "overall_r2": round(float(np.mean(r2_list)), 3),
        "per_target_metrics": per_target_metrics,
        "feature_importances": dict(
            sorted(feature_importance_map.items(), key=lambda kv: kv[1], reverse=True)
        ),
        "artifacts": {
            "model_file": str(MODEL_PATH.name),
            "actual_vs_predicted_plot": str(ACTUAL_VS_PRED_PLOT_PATH.name),
            "feature_importance_plot": str(FEATURE_IMPORTANCE_PLOT_PATH.name),
        },
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    METADATA_PATH.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata
