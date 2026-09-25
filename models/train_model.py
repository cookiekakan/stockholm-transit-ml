"""Train the delay prediction model on historical_features from Neon.

- Data is loaded from PostgreSQL/Neon.
- Features are shared with the inference pipeline through get_model_features().
- Train/test split is chronological by service_date.
- Evaluation includes R², MAE, RMSE and a current-delay baseline.
- Artifacts include the trained model, metrics and diagnostic plots.
"""

import sys
from pathlib import Path

## Add project root to sys.path so src/ imports work when running this file directly.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import pickle

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.model_selection import RandomizedSearchCV, TimeSeriesSplit

from src.features.build_features import get_model_features
from src.storage.postgres import load_training_data

# Model file path
MODEL_PATH = PROJECT_ROOT / "models" / "model.pkl"
METRICS_PATH = PROJECT_ROOT / "models" / "training_metrics.csv"
FEATURE_IMPORTANCE_CSV_PATH = PROJECT_ROOT / "models" / "feature_importance.csv"
FEATURE_IMPORTANCE_PNG_PATH = PROJECT_ROOT / "models" / "feature_importance.png"
PREDICTED_VS_ACTUAL_PATH = PROJECT_ROOT / "models" / "predicted_vs_actual.png"


# Training and prediction functions
def time_based_split(df, train_fraction=0.8):
    """Split a DataFrame chronologically by service_date.

    Splitting at day level (not row level) prevents data leakage:
    rows from the same day are correlated (weather, traffic conditions),
    so mixing the same day between train and test would be methodologically
    wrong.

    A percentage-based split (default 80/20) is used instead of a hardcoded
    date, so the split scales automatically as more days of data accumulate.
    """
    unique_dates = sorted(df["service_date"].unique())
    split_index = int(len(unique_dates) * train_fraction)

    train_dates = set(unique_dates[:split_index])
    test_dates = set(unique_dates[split_index:])

    train_df = df[df["service_date"].isin(train_dates)].copy()
    test_df = df[df["service_date"].isin(test_dates)].copy()

    return train_df, test_df

def day_based_cv_splits(df, n_splits=5):
    """Create chronological CV splits without splitting individual service dates."""
    unique_dates = np.array(sorted(df["service_date"].dropna().unique()))

    splitter = TimeSeriesSplit(n_splits=n_splits)
    cv_splits = []

    for train_date_idx, validation_date_idx in splitter.split(unique_dates):
        train_dates = set(unique_dates[train_date_idx])
        validation_dates = set(unique_dates[validation_date_idx])

        train_idx = np.flatnonzero(
            df["service_date"].isin(train_dates).to_numpy()
        )
        validation_idx = np.flatnonzero(
            df["service_date"].isin(validation_dates).to_numpy()
        )

        cv_splits.append((train_idx, validation_idx))

    return cv_splits


def train():
    df = load_training_data()

    # target_minutes_after_departure: minutes after scheduled departure before
    # the final delay value became known. Used for validation/monitoring only,
    # not as model input.

    train_df, test_df = time_based_split(df, train_fraction=0.8)

    n_train, n_test = len(train_df), len(test_df)
    train_min, train_max = train_df['prediction_time'].min(), train_df['prediction_time'].max()
    test_min, test_max = test_df['prediction_time'].min(), test_df['prediction_time'].max()

    print(f"Train rows: {n_train} | prediction_time range: {train_min} -> {train_max}")
    print(f"Test rows: {n_test} | prediction_time range: {test_min} -> {test_max}")

    if train_max > test_min:
        raise ValueError(
            f"Time-based split invalid: last train timestamp ({train_max}) "
            f"is later than first test timestamp ({test_min})."
        )

    print("Verified: last train timestamp is not later than first test timestamp.")

    # Prepare training and test data
    x_train = get_model_features(train_df).values
    y_train = train_df['final_delay'].to_numpy()

    x_test = get_model_features(test_df).values
    y_test = test_df['final_delay'].to_numpy()

    cv_splits = day_based_cv_splits(
        train_df,
        n_splits=5,
    )

    base_model = RandomForestRegressor(
        random_state=42,
        n_jobs=1,
    )

    param_distributions = {
        "n_estimators": [100, 200, 300],
        "max_depth": [8, 12, 15, 20],
        "min_samples_split": [2, 5, 10, 20],
        "min_samples_leaf": [1, 2, 5, 10],
        "max_features": ["sqrt", 0.5, 0.75, 1.0],
    }

    search = RandomizedSearchCV(
        estimator=base_model,
        param_distributions=param_distributions,
        n_iter=20,
        scoring="neg_mean_absolute_error",
        cv=cv_splits,
        random_state=42,
        n_jobs=-1,
        verbose=1,
    )

    search.fit(x_train, y_train)

    model = search.best_estimator_

    if not isinstance(model, RandomForestRegressor):
        raise TypeError(
            "Expected RandomForestRegressor from RandomizedSearchCV."
        )


    print(f"Best CV MAE: {-search.best_score_:.2f} seconds")
    print(f"Best parameters: {search.best_params_}")


    # # Evaluate model performance on the test set
    test_score = model.score(x_test, y_test)
    print(f"Test R^2 score: {test_score:.4f}")

    # # Evaluate model performance using MAE and RMSE
    y_test_hat = model.predict(x_test)

    mae = mean_absolute_error(y_test, y_test_hat)
    rmse = np.sqrt(mean_squared_error(y_test, y_test_hat))
    print(f"Test MAE: {mae:.2f} seconds")
    print(f"Test RMSE: {rmse:.2f} seconds")


    # Naive baseline: predict final_delay = current_delay (no model at all).
    # Shows how much the trained model actually adds beyond the single
    # dominant feature identified in the feature importance analysis below.
    baseline_mae = mean_absolute_error(y_test, test_df['current_delay'])
    baseline_rmse = np.sqrt(mean_squared_error(y_test, test_df['current_delay']))
    print(f"Baseline MAE (predict = current_delay): {baseline_mae:.2f} seconds")
    print(f"Baseline RMSE (predict = current_delay): {baseline_rmse:.2f} seconds")

    # Feature importance analysis
    feature_names = get_model_features(train_df).columns
    importances = model.feature_importances_

    feature_importance_df = pd.DataFrame({
        'feature': feature_names,
        'importance': importances
        }).sort_values('importance', ascending=False)

    print(feature_importance_df)

    # Save feature importance to CSV and plot it
    feature_importance_df.to_csv(FEATURE_IMPORTANCE_CSV_PATH, index=False)
    print(f"Feature importance saved to {FEATURE_IMPORTANCE_CSV_PATH}")

    _, ax = plt.subplots(figsize=(8, 5))
    ax.barh(feature_importance_df['feature'], feature_importance_df['importance'])
    ax.set_xlabel('Importance')
    ax.set_title('Feature Importance')
    ax.invert_yaxis()  # Highest importance at the top
    plt.tight_layout()
    plt.savefig(FEATURE_IMPORTANCE_PNG_PATH)

    # Plot predicted vs actual final_delay values
    _, ax = plt.subplots(figsize=(6, 6))
    ax.scatter(y_test, y_test_hat, alpha=0.5, edgecolor='k', linewidth=0.3)

    lims = (min(y_test.min(), y_test_hat.min()), max(y_test.max(), y_test_hat.max()))
    ax.plot(lims, lims, 'r--', linewidth=1.5, label='y = x (perfect prediction)')

    ax.set_xlabel('Actual (y_test)')
    ax.set_ylabel('Predicted (y_test_hat)')
    ax.set_title('Predicted vs Actual')
    ax.legend()
    ax.set_xlim(lims)
    ax.set_ylim(lims)
    ax.set_aspect('equal', adjustable='box')

    plt.tight_layout()
    plt.savefig(PREDICTED_VS_ACTUAL_PATH)
    print(f"Model visuals saved to {FEATURE_IMPORTANCE_PNG_PATH} & {PREDICTED_VS_ACTUAL_PATH}")

    # Save the trained model
    with open(MODEL_PATH, 'wb') as f:
        pickle.dump({'model': model}, f)

    model_size_mb = MODEL_PATH.stat().st_size / (1024 * 1024)

    print(f"Model saved to {MODEL_PATH}")
    print(f"Model size: {model_size_mb:.2f} MB")

    model_params = model.get_params()

    metrics = pd.DataFrame([{
    "run_timestamp": pd.Timestamp.now(tz="UTC"),
    "n_train": n_train,
    "n_test": n_test,
    "train_min": train_min,
    "train_max": train_max,
    "test_min": test_min,
    "test_max": test_max,
    "test_r2": test_score,
    "test_mae": mae,
    "test_rmse": rmse,
    "baseline_mae": baseline_mae,
    "baseline_rmse": baseline_rmse,
    "model_size_mb": model_size_mb,
    "model_type": type(model).__name__,
    "target_type": "final_delay",
    "rf_n_estimators": model_params["n_estimators"],
    "rf_max_depth": model_params["max_depth"],
    "rf_min_samples_split": model_params["min_samples_split"],
    "rf_min_samples_leaf": model_params["min_samples_leaf"],
    "rf_max_features": model_params["max_features"],
    "rf_random_state": model_params["random_state"],
    "cv_mae": -search.best_score_
    }])

    metrics.to_csv(METRICS_PATH, index=False)
    print(f"Training metrics saved to {METRICS_PATH}")


def predict(csv_path, model_path=MODEL_PATH):
    """Load the trained model and run predictions on a CSV of feature data.

    The CSV is expected to already contain the MODEL_FEATURES columns
    (current_delay, minutes_to_departure, scheduled_hour, weekday,
    is_weekend, travel_direction_code). Extra columns (e.g. final_delay,
    service_date, prediction_time) are fine and simply ignored.

    Usage::
        from models.train_model import predict
        preds = predict('predict_delay_sample.csv')

    Returns a numpy array of predicted final_delay values (same unit
    as the final_delay column in historical_features).
    """
    with open(model_path, 'rb') as f:
        saved = pickle.load(f)
    model = saved['model']

    df = pd.read_csv(csv_path)

    x = get_model_features(df).values

    return model.predict(x)


if __name__ == "__main__":
    train()
