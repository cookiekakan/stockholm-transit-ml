"""Version 2 of the delay prediction model.

Changes from v1:
- Training data is read from Neon (Postgres) instead of a local Parquet file.
- Train/test split is chronological (time-based) instead of random:
  the oldest ~80% of observations are used for training,
  the newest ~20% are used for testing.
  This better reflects real-world usage, where the model is trained
  on past data and evaluated on more recent data.
- No changes yet to feature engineering or model type (still RandomForestRegressor).
"""

import pandas as pd
import pickle
import matplotlib.pyplot as plt

from sklearn.ensemble import RandomForestRegressor

from src.storage.postgres import get_historical_features

# NOTE: LightGBM and XGBoost can be considered with a larger dataset.
# For this smaller dataset, Random Forest is used instead,
# since it's simpler to reason about and
# doesn't need as much tuning to avoid overfitting on a small sample.

MODEL_PATH = "model_v2.pkl"

# Datetime columns that get decomposed into hour / weekday / month features.
# Format: {column_name: prefix_used_in_the_new_feature_names}
DATETIME_COLUMNS = {
    'scheduled_departure': 'sched',
    'prediction_time': 'pred',
    'target_time': 'targ',
}


def add_datetime_features(df):
    """Decompose each column in DATETIME_COLUMNS into hour/weekday/month
    features, then drop the original datetime columns."""
    for col, prefix in DATETIME_COLUMNS.items():
        df[f'{prefix}_hour'] = df[col].dt.hour
        df[f'{prefix}_weekday'] = df[col].dt.weekday
        df[f'{prefix}_month'] = df[col].dt.month
    df = df.drop(columns=list(DATETIME_COLUMNS.keys()))
    return df


def preprocess(df, stop_id_categories=None):
    """Apply the same preprocessing used during training, so the model sees
    identical feature columns.

    stop_id_categories: the categories captured during training. Required at
    prediction time so stop_id gets mapped to the SAME codes as during
    training, instead of being re-derived from whatever stop_ids happen to
    appear in the new sample (which could assign 1 -> 0 instead of 2 -> 0
    if the sample doesn't contain both platforms).
    """
    df = df.copy()

    for col in ['trip_id',
                'service_date',
                'target_minutes_after_departure',
                'travel_direction',
                'source',
                'created_at'
                ]:
        if col in df.columns:
            df = df.drop(columns=[col])

    if stop_id_categories is not None:
        df['stop_id'] = pd.Categorical(df['stop_id'], categories=stop_id_categories).codes
    else:
        df['stop_id'] = df['stop_id'].astype('category').cat.codes

    df['scheduled_departure'] = df['scheduled_departure'].dt.tz_convert('UTC')

    df = add_datetime_features(df)

    return df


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
    df = get_historical_features()

    # target_minutes_after_departure: minutes after scheduled departure before
    # the final delay value became known. Used for validation/monitoring only,
    # not as model input.

    # Time-based split happens BEFORE preprocess(), because preprocess()
    # drops service_date, which the split needs.
    train_df, test_df = time_based_split(df, train_fraction=0.8)

    n_train, n_test = len(train_df), len(test_df)
    train_min, train_max = train_df['prediction_time'].min(), train_df['prediction_time'].max()
    test_min, test_max = test_df['prediction_time'].min(), test_df['prediction_time'].max()

    print(f"Train rows: {n_train} | prediction_time range: {train_min} -> {train_max}")
    print(f"Test rows:  {n_test} | prediction_time range: {test_min} -> {test_max}")

    if train_max > test_min:
        raise ValueError(
            f"Time-based split invalid: last train timestamp ({train_max}) "
            f"is later than first test timestamp ({test_min})."
        )
    print("Verified: last train timestamp is not later than first test timestamp.")

    stop_id_categories = df['stop_id'].astype('category').cat.categories

    train_df = preprocess(train_df, stop_id_categories=stop_id_categories)
    test_df = preprocess(test_df, stop_id_categories=stop_id_categories)

    x_train, y_train = train_df.drop(columns=['final_delay']).values, train_df['final_delay'].values
    x_test, y_test = test_df.drop(columns=['final_delay']).values, test_df['final_delay'].values
    y_train = y_train.ravel()
    y_test = y_test.ravel()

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
        pickle.dump({'model': rf_model, 'stop_id_categories': stop_id_categories}, f)

    print(f"Model saved to {MODEL_PATH}")


def predict(csv_path, model_path=MODEL_PATH):
    """Load the trained model and run predictions on a CSV of raw feature
    data (same raw columns/format as the original parquet, minus the
    target columns).

    Usage::
        from model_v2 import predict
        preds = predict('predict_delay_sample.csv')

    Returns a numpy array of predicted final_delay value in minutes.
    """
    with open(model_path, 'rb') as f:
        saved = pickle.load(f)
    model = saved['model']
    stop_id_categories = saved['stop_id_categories']

    df = pd.read_csv(csv_path, parse_dates=[
        'scheduled_departure', 'prediction_time', 'target_time'
    ])

    df = preprocess(df, stop_id_categories=stop_id_categories)

    if 'final_delay' in df.columns:
        df = df.drop(columns=['final_delay'])

    return model.predict(df.values)


if __name__ == "__main__":
    train()
