"""Version 2.1 of the delay prediction model.

Changes from v2 (this file):
- Training data is now read via load_training_data() instead of
  get_historical_features(). load_training_data() selects exactly the
  columns needed (service_date, prediction_time, the MODEL_FEATURES
  columns, and final_delay), already computed in the database, instead
  of raw columns that then needed local preprocessing.
- Feature selection goes through get_model_features() in
  src/features/build_features.py (MODEL_FEATURES), the same feature
  list shared between training and live prediction, so feature
  engineering cannot drift between the two.
- Removed preprocess() / add_datetime_features() / DATETIME_COLUMNS
  entirely. That logic decomposed target_time into
  targ_hour/targ_weekday/targ_month and kept them as model features,
  which is a data leakage bug: target_time only becomes known once the
  trip has already arrived, at the same moment final_delay becomes
  known. It also dropped stop_id/travel_direction/source/created_at by
  hand; load_training_data() + get_model_features() make that
  unnecessary since only MODEL_FEATURES columns are selected/used.
- predict() rewritten to match: no more stop_id_categories, no more
  raw datetime parsing. It expects a CSV that already has the
  MODEL_FEATURES columns (current_delay, minutes_to_departure,
  scheduled_hour, weekday, is_weekend, travel_direction_code).

Kept unchanged from v2:
- Chronological (time-based) train/test split at service_date (day)
  level, oldest ~80% train / newest ~20% test, with row counts,
  timestamp ranges, and the train_max <= test_min check printed and
  verified at runtime.

Known limitations (not fixed in this version):
- Only ~21 days of historical data exist; the small test set means
  evaluation metrics should be treated as indicative, not robust.
- load_training_data() reads the ENTIRE historical_features table on
  every call; no date filtering or pagination yet.
"""

import pandas as pd
import pickle
import matplotlib.pyplot as plt

from sklearn.ensemble import RandomForestRegressor

from src.storage.postgres import load_training_data
from src.features.build_features import get_model_features

# NOTE: LightGBM and XGBoost can be considered with a larger dataset.
# For this smaller dataset, Random Forest is used instead,
# since it's simpler to reason about and
# doesn't need as much tuning to avoid overfitting on a small sample.

MODEL_PATH = "model_v2.pkl"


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

    y_test_hat = rf_model.predict(x_test)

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
