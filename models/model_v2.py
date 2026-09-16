"""Delay prediction model, trained on historical_features from Neon.

- Training data: load_training_data() (src/storage/postgres.py).
  Features: get_model_features() / MODEL_FEATURES (src/features/build_features.py),
  shared with live prediction so the two paths cannot drift apart.
- Train/test split: chronological, by service_date (day-level), oldest
  ~80% train / newest ~20% test. Prevents same-day leakage and mimics
  real future prediction.
- Evaluation: R^2, MAE, RMSE, plus a naive baseline (predict = current_delay).
  Current result: the trained model does not yet clearly beat the
  baseline (MAE ~19.6 vs ~19.5 min) -- an open problem, not solved.
- Feature importance: current_delay dominates (~86%); other features
  contribute little with the current ~21 days of data.
- Artifacts: models/model.pkl (gitignored, ~110+ MB; long-term versioning
  belongs on Hugging Face Hub, not Git), feature_importance.csv/.png,
  training_metrics.csv (overwritten per run), predicted_vs_actual.png.

Known limitations: small dataset (~21 days); load_training_data() always
reads the full table, no date filtering/pagination yet.
"""

import sys
from pathlib import Path

from sklearn import metrics

## Add project root to sys.path so src/ imports work when running this file directly.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
import pickle
import matplotlib.pyplot as plt
import numpy as np

from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.ensemble import RandomForestRegressor

from src.storage.postgres import load_training_data
from src.features.build_features import get_model_features

# NOTE: LightGBM and XGBoost can be considered with a larger dataset.
# For this smaller dataset, Random Forest is used instead,
# since it's simpler to reason about and
# doesn't need as much tuning to avoid overfitting on a small sample.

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

    rf_model = RandomForestRegressor(
        n_estimators=500,
        random_state=42,
        n_jobs=-1
    )

    rf_model.fit(x_train, y_train)

    # Evaluate model performance on the test set
    test_score = rf_model.score(x_test, y_test)
    print(f"Test R^2 score: {test_score:.4f}")

    # Evaluate model performance using MAE and RMSE
    y_test_hat = rf_model.predict(x_test)

    mae = mean_absolute_error(y_test, y_test_hat)
    rmse = np.sqrt(mean_squared_error(y_test, y_test_hat))
    print(f"Test MAE: {mae:.2f} minutes")
    print(f"Test RMSE: {rmse:.2f} minutes")

    # Naive baseline: predict final_delay = current_delay (no model at all).
    # Shows how much the trained model actually adds beyond the single
    # dominant feature identified in the feature importance analysis below.
    baseline_mae = mean_absolute_error(y_test, test_df['current_delay'])
    baseline_rmse = np.sqrt(mean_squared_error(y_test, test_df['current_delay']))
    print(f"Baseline MAE (predict = current_delay): {baseline_mae:.2f} minutes")
    print(f"Baseline RMSE (predict = current_delay): {baseline_rmse:.2f} minutes")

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
    }])

    metrics.to_csv(METRICS_PATH, index=False)
    print(f"Training metrics saved to {METRICS_PATH}")

    # Feature importance analysis
    feature_names = get_model_features(train_df).columns
    importances = rf_model.feature_importances_

    feature_importance_df = pd.DataFrame({
        'feature': feature_names,
        'importance': importances
        }).sort_values('importance', ascending=False)

    print(feature_importance_df)

    # Save feature importance to CSV and plot it
    feature_importance_df.to_csv(FEATURE_IMPORTANCE_CSV_PATH, index=False)
    print(f"Feature importance saved to {FEATURE_IMPORTANCE_CSV_PATH}")

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(feature_importance_df['feature'], feature_importance_df['importance'])
    ax.set_xlabel('Importance')
    ax.set_title('Feature Importance')
    ax.invert_yaxis()  # Highest importance at the top
    plt.tight_layout()
    plt.savefig(FEATURE_IMPORTANCE_PNG_PATH)

    y_test_hat = rf_model.predict(x_test)

    # Plot predicted vs actual final_delay values
    fig, ax = plt.subplots(figsize=(6, 6))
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

    # Save the trained model to disk
    with open(MODEL_PATH, 'wb') as f:
        pickle.dump({'model': rf_model}, f)

    print(f"Model saved to {MODEL_PATH}")


def predict(csv_path, model_path=MODEL_PATH):
    """Load the trained model and run predictions on a CSV of feature data.

    The CSV is expected to already contain the MODEL_FEATURES columns
    (current_delay, minutes_to_departure, scheduled_hour, weekday,
    is_weekend, travel_direction_code). Extra columns (e.g. final_delay,
    service_date, prediction_time) are fine and simply ignored.

    Usage::
        from model_v2_1 import predict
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
