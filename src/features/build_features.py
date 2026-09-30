import pandas as pd

PREDICTION_MINUTES = 5.0
PREDICTION_TOLERANCE_MINUTES = 0.5

STOCKHOLM_TZ = "Europe/Stockholm"


# KoDa platform IDs at Rågsved.
KODA_DIRECTION_MAP = {
    "9022001001711001": "towards_city",
    "9022001001711002": "towards_hagsatra",
}


# Destinations observed in Trafiklab Realtime for line 19 at Rågsved.
REALTIME_DIRECTION_MAP = {
    "Hagsätra": "towards_hagsatra",
    "Hässelby strand": "towards_city",
    "Vällingby": "towards_city",
    "Åkeshov": "towards_city",
    "Alvik": "towards_city",
    "Odenplan": "towards_city",
}


# Numeric representation used by models that cannot consume strings directly.
TRAVEL_DIRECTION_CODES = {
    "towards_hagsatra": 0,
    "towards_city": 1,
}


# These are the columns the model is allowed to use.
# We can change this list later when the model work is finalized.
MODEL_FEATURES = [
    "current_delay",
    "minutes_to_departure",
    "scheduled_hour",
    "weekday",
    "is_weekend",
    "travel_direction_code",
]


def _require_columns(df, required_columns, source_name):
    """Raise a clear error if required input columns are missing."""
    missing = set(required_columns) - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing required {source_name} columns: {sorted(missing)}"
        )


def _normalize_common_columns(df):
    """
    Normalize timestamps and numeric columns so KoDa and Realtime
    use the same canonical representation.
    """
    df = df.copy()

    # Store actual timestamps consistently as timezone-aware UTC.
    df["scheduled_departure"] = pd.to_datetime(
        df["scheduled_departure"],
        utc=True,
    )

    df["prediction_time"] = pd.to_datetime(
        df["prediction_time"],
        utc=True,
    )

    # Historical KoDa data also contains target_time.
    # It is facit metadata, never a model feature.
    if "target_time" in df.columns:
        df["target_time"] = pd.to_datetime(
            df["target_time"],
            utc=True,
        )

    df["current_delay"] = (
        pd.to_numeric(
            df["current_delay"],
            errors="coerce",
        )
        .astype("float64")
    )

    df["minutes_to_departure"] = (
        (
            df["scheduled_departure"]
            - df["prediction_time"]
        ).dt.total_seconds()
        / 60
    ).astype("float64")

    return df


def build_koda_features(df):
    """
    Convert KoDa Gold data into the canonical feature representation.

    Historical target/facit columns such as final_delay and target_time
    are preserved in the DataFrame, but are NOT model features.
    """
    df = df.copy()

    _require_columns(
        df,
        required_columns={
            "trip_id",
            "stop_id",
            "prediction_time",
            "scheduled_departure",
            "current_delay",
            "service_date",
        },
        source_name="KoDa",
    )

    df["stop_id"] = df["stop_id"].astype(str)

    df["travel_direction"] = (
        df["stop_id"]
        .map(KODA_DIRECTION_MAP)
    )

    unknown_stops = df.loc[
        df["travel_direction"].isna(),
        "stop_id",
    ].dropna().unique()

    if len(unknown_stops) > 0:
        raise ValueError(
            "Unknown KoDa stop_id values for travel direction: "
            f"{unknown_stops.tolist()}"
        )

    df = _normalize_common_columns(df)

    return df


def build_realtime_features(df):
    """
    Convert Trafiklab Realtime Silver data into the same canonical
    representation used by KoDa.
    """
    df = df.copy()

    _require_columns(
        df,
        required_columns={
            "trip_id",
            "stop_id",
            "scheduled",
            "source_timestamp",
            "delay",
            "direction",
        },
        source_name="Realtime",
    )

    df = df.rename(
        columns={
            "scheduled": "scheduled_departure",
            "source_timestamp": "prediction_time",
            "delay": "current_delay",
        }
    )

    direction = (
        df["direction"]
        .astype("string")
        .str.strip()
    )

    df["travel_direction"] = (
        direction.map(REALTIME_DIRECTION_MAP)
    )

    unknown_directions = direction[
        df["travel_direction"].isna()
    ].dropna().unique()

    if len(unknown_directions) > 0:
        raise ValueError(
            "Unknown Realtime directions: "
            f"{unknown_directions.tolist()}"
        )

    df = _normalize_common_columns(df)

    df["service_date"] = (
        df["scheduled_departure"]
        .dt.tz_convert(STOCKHOLM_TZ)
        .dt.strftime("%Y-%m-%d")
    )

    return df


def add_model_features(df):
    """
    Create features shared by training and live prediction.

    IMPORTANT:
    This function must be used by BOTH training and inference so that
    feature engineering cannot drift between them.
    """
    df = df.copy()

    _require_columns(
        df,
        required_columns={
            "scheduled_departure",
            "travel_direction",
            "current_delay",
            "minutes_to_departure",
        },
        source_name="canonical feature",
    )

    scheduled_local = (
        pd.to_datetime(
            df["scheduled_departure"],
            utc=True,
        )
        .dt.tz_convert(STOCKHOLM_TZ)
    )

    df["scheduled_hour"] = scheduled_local.dt.hour
    df["weekday"] = scheduled_local.dt.dayofweek

    # Integer rather than bool keeps the model input very explicit.
    df["is_weekend"] = (
        df["weekday"] >= 5
    ).astype(int)

    df["travel_direction_code"] = (
        df["travel_direction"]
        .map(TRAVEL_DIRECTION_CODES)
    )

    if df["travel_direction_code"].isna().any():
        unknown = (
            df.loc[
                df["travel_direction_code"].isna(),
                "travel_direction",
            ]
            .dropna()
            .unique()
        )

        raise ValueError(
            "Unknown canonical travel_direction values: "
            f"{unknown.tolist()}"
        )

    df["scheduled_hour"] = (
        df["scheduled_hour"].astype("int64")
    )

    df["weekday"] = (
        df["weekday"].astype("int64")
    )

    df["is_weekend"] = (
        df["is_weekend"].astype("int64")
    )

    df["travel_direction_code"] = (
        df["travel_direction_code"].astype("int64")
    )

    return df


def get_model_features(df):
    """
    Return exactly the columns that may be passed to model.fit()
    or model.predict().
    """
    _require_columns(
        df,
        required_columns=MODEL_FEATURES,
        source_name="model feature",
    )

    return df[MODEL_FEATURES].copy()


def select_prediction_candidates(df):
    """
    Select rows that are within the prediction window.

    With the current configuration, predictions are made
    approximately 5 minutes before scheduled departure.
    """
    _require_columns(
        df,
        required_columns={
            "minutes_to_departure",
        },
        source_name="prediction candidate",
    )

    lower_bound = (
        PREDICTION_MINUTES
        - PREDICTION_TOLERANCE_MINUTES
    )

    upper_bound = (
        PREDICTION_MINUTES
        + PREDICTION_TOLERANCE_MINUTES
    )

    return df[
        df["minutes_to_departure"].between(
            lower_bound,
            upper_bound,
            inclusive="both",
        )
    ].copy()


def select_closest_realtime_candidates(
    df,
    tolerance_minutes=2.5,
):
    """
    Select the realtime observation closest to the configured
    prediction time for each trip.

    The wider tolerance is used because the production realtime
    collector currently runs every five minutes.
    """
    _require_columns(
        df,
        required_columns={
            "service_date",
            "trip_id",
            "stop_id",
            "prediction_time",
            "minutes_to_departure",
        },
        source_name="realtime prediction candidate",
    )

    lower_bound = (
        PREDICTION_MINUTES
        - tolerance_minutes
    )

    upper_bound = (
        PREDICTION_MINUTES
        + tolerance_minutes
    )

    candidates = df[
        df["minutes_to_departure"].between(
            lower_bound,
            upper_bound,
            inclusive="both",
        )
    ].copy()

    if candidates.empty:
        return candidates

    candidates["distance_from_prediction_time"] = (
        candidates["minutes_to_departure"]
        - PREDICTION_MINUTES
    ).abs()

    candidates = (
        candidates
        .sort_values(
            [
                "service_date",
                "trip_id",
                "stop_id",
                "distance_from_prediction_time",
                "prediction_time",
            ]
        )
        .drop_duplicates(
            subset=[
                "service_date",
                "trip_id",
                "stop_id",
            ],
            keep="first",
        )
        .drop(
            columns=[
                "distance_from_prediction_time",
            ]
        )
    )

    return candidates