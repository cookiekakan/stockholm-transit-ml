import pandas as pd


CANONICAL_COLUMNS = [
    "trip_id",
    "stop_id",
    "prediction_time",
    "scheduled_departure",
    "minutes_to_departure",
    "current_delay",
    "service_date",
]


MODEL_FEATURES = [
    "current_delay",
    "minutes_to_departure",
    "scheduled_hour",
    "weekday",
    "is_weekend",
]


def build_realtime_features(df):
    df = df.copy()

    required_columns = {
        "trip_id",
        "stop_id",
        "scheduled",
        "source_timestamp",
        "delay",
    }

    missing = required_columns - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing required realtime columns: {missing}"
        )

    df = df.rename(
        columns={
            "scheduled": "scheduled_departure",
            "source_timestamp": "prediction_time",
            "delay": "current_delay",
        }
    )

    df["scheduled_departure"] = (
        pd.to_datetime(
            df["scheduled_departure"],
            utc=True,
        )
        .dt.tz_convert("Europe/Stockholm")
    )

    df["prediction_time"] = pd.to_datetime(
        df["prediction_time"],
        utc=True,
    )

    df["current_delay"] = pd.to_numeric(
        df["current_delay"],
        errors="coerce",
    )

    df["minutes_to_departure"] = (
        (
            df["scheduled_departure"]
            - df["prediction_time"]
        ).dt.total_seconds()
        / 60
    )

    df["service_date"] = (
        df["scheduled_departure"]
        .dt.strftime("%Y-%m-%d")
    )

    return df[CANONICAL_COLUMNS]

# Data manipulation should be here

def add_model_features(df):
    df = df.copy()

    scheduled_local = pd.to_datetime(
        df["scheduled_departure"],
        utc=True,
    ).dt.tz_convert("Europe/Stockholm")

    df["scheduled_hour"] = (
        scheduled_local.dt.hour
    )

    df["weekday"] = (
        scheduled_local.dt.dayofweek
    )

    df["is_weekend"] = (
        df["weekday"] >= 5
    )

    return df