'''Version 1 of a simple, loadable model.
- Using Random Forest for regression
- Limited features
- No scaling
- No feature engineering (beyond datetime decomposition)
'''

import pandas as pd
import pickle
import matplotlib.pyplot as plt

from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split

# NOTE: LightGBM and XGBoost can be considered with a larger dataset.
# For this smaller dataset, Random Forest is used instead, 
# since it's simpler to reason about and
# doesn't need as much tuning to avoid overfitting on a small sample.

MODEL_PATH = "model_v1.pkl"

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

    # drop columns not used as model input (if present)
    for col in ['trip_id', 'service_date', 'target_minutes_after_departure']:
        if col in df.columns:
            df = df.drop(columns=[col])

    # stop_id: object -> category codes (platform 1 or 2)
    if stop_id_categories is not None:
        df['stop_id'] = pd.Categorical(df['stop_id'], categories=stop_id_categories).codes
    else:
        df['stop_id'] = df['stop_id'].astype('category').cat.codes

    # UTC conversion must happen BEFORE datetime features are extracted,
    # so sched_hour etc. line up with pred_hour / targ_hour (already UTC)
    df['scheduled_departure'] = df['scheduled_departure'].dt.tz_convert('UTC')

    df = add_datetime_features(df)

    return df


def train():
    df = pd.read_parquet(
        "C:/Users/OliviaReponen/Data-engineering/group-project/team1/data/gold/training/datasets/ragsved_line19_training_2026-08-17_to_2026-08-23.parquet")

    ''' target_minutes_after_departure: Number of minutes after scheduled departure before the final delay value became known.
    Used for validation and later monitoring, not as model input'''

    # capture stop_id categories BEFORE encoding, so predict() can reuse
    # the exact same stop_id -> code mapping later
    stop_id_categories = df['stop_id'].astype('category').cat.categories

    df = preprocess(df, stop_id_categories=stop_id_categories)

    x, y = df.drop(columns=['final_delay']).values, df['final_delay'].values
    y = y.ravel()

    # split into test/train sets with a fixed random state, so we can reproduce our results
    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.1, random_state=42)

    rf_model = RandomForestRegressor(
        n_estimators=500,
        random_state=42,
        n_jobs=-1
    )
    rf_model.fit(x_train, y_train)

    y_test_hat = rf_model.predict(x_test)

    fig, ax = plt.subplots(figsize=(6, 6))
    ax.scatter(y_test, y_test_hat, alpha=0.5, edgecolor='k', linewidth=0.3)

    # y = x reference line
    lims = [min(y_test.min(), y_test_hat.min()), max(y_test.max(), y_test_hat.max())]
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

    # Save the model together with the stop_id category mapping, so
    # predict() later encodes stop_id exactly the same way training did.
    with open(MODEL_PATH, 'wb') as f:
        pickle.dump({'model': rf_model, 'stop_id_categories': stop_id_categories}, f)

    print(f"Model saved to {MODEL_PATH}")


def predict(csv_path, model_path=MODEL_PATH):
    """Load the trained model and run predictions on a CSV of raw feature
    data (same raw columns/format as the original parquet, minus the
    target columns).

    Usage::
        from model_v1 import predict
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

    # NOTE: if scheduled_departure loses its Europe/Stockholm timezone info
    # when round-tripped through CSV, localize it before calling preprocess:
    # df['scheduled_departure'] = df['scheduled_departure'].dt.tz_localize('Europe/Stockholm')

    df = preprocess(df, stop_id_categories=stop_id_categories)

    # drop target column if it happens to be present in the sample csv
    if 'final_delay' in df.columns:
        df = df.drop(columns=['final_delay'])

    return model.predict(df.values)

if __name__ == "__main__":
    train()
