"""Delay prediction model, trained on historical_features from Neon.

Data access:
- Training data comes from load_training_data() in src/storage/postgres.py.
  That function selects exactly the columns needed for training directly
  in SQL (service_date, prediction_time, the MODEL_FEATURES columns, and
  final_delay), rather than pulling every raw column and preprocessing
  them locally in this file.
- Feature selection goes through get_model_features() in
  src/features/build_features.py (MODEL_FEATURES). Training and live
  prediction both import from that single list, so the two code paths
  cannot drift apart on which columns count as model input.

Train/test split:
- Chronological (time-based) split at service_date (day) level: the
  oldest ~80% of days are used for training, the newest ~20% for
  testing. Splitting at day level, not row level, avoids leaking
  same-day correlation (weather, traffic conditions) between train
  and test.
- Row counts, prediction_time ranges for both sets, and a runtime check
  that the last train timestamp is not later than the first test
  timestamp are printed and verified when train() runs.

Not included in this version:
- No preprocess() / add_datetime_features() / DATETIME_COLUMNS step.
  An earlier version decomposed target_time into targ_hour /
  targ_weekday / targ_month and used those as model features. That is a
  data leakage bug: target_time only becomes known once a trip has
  already arrived, at the same moment final_delay becomes known, so it
  cannot be a legitimate input feature. Restricting training to
  MODEL_FEATURES columns via get_model_features() removes this risk by
  construction rather than by manually dropping columns after the fact.
- predict() takes a CSV that already has the MODEL_FEATURES columns
  (current_delay, minutes_to_departure, scheduled_hour, weekday,
  is_weekend, travel_direction_code). No stop_id category mapping and
  no raw datetime parsing are needed, since those columns are not part
  of MODEL_FEATURES.

Known limitations:
- Small historical data sets resulting in a small test set, so
  evaluation metrics should be treated as indicative, not
  robust.
- load_training_data() reads the ENTIRE historical_features table on
  every call; no date filtering or pagination yet.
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

MODEL_PATH = "model.pkl"

## Training and prediction functions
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

    metrics.to_csv("training_metrics.csv", index=False)
    print("Training metrics saved to training_metrics.csv")

    # Feature importance analysis
    feature_names = get_model_features(train_df).columns
    importances = rf_model.feature_importances_

    feature_importance_df = pd.DataFrame({
        'feature': feature_names,
        'importance': importances
        }).sort_values('importance', ascending=False)

    print(feature_importance_df)

    # Save feature importance to CSV and plot it
    feature_importance_df.to_csv('feature_importance.csv', index=False)

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(feature_importance_df['feature'], feature_importance_df['importance'])
    ax.set_xlabel('Importance')
    ax.set_title('Feature Importance')
    ax.invert_yaxis()  # Highest importance at the top
    plt.tight_layout()
    plt.savefig('feature_importance.png')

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
    plt.savefig('predicted_vs_actual.png')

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
