import numpy as np
import pandas as pd


REQUIRED_COLUMNS = [
    "trip_id",
    "stop_id",
    "prediction_time",
    "scheduled_departure",
    "current_delay",
    "minutes_to_departure",
    "service_date",
    "travel_direction",
]


VALID_DIRECTIONS = {
    "towards_hagsatra",
    "towards_city",
}


def validate_features(df, source_name="features"):
    """
    Validate canonical feature data before it is used further
    in the pipeline.

    Raises ValueError if invalid data is found.
    """
    errors = []

    # 1. Required columns
    missing_columns = (
        set(REQUIRED_COLUMNS)
        - set(df.columns)
    )

    if missing_columns:
        errors.append(
            f"Missing columns: {sorted(missing_columns)}"
        )

        # Other checks depend on these columns existing.
        raise ValueError(
            f"{source_name} validation failed:\n"
            + "\n".join(errors)
        )

    # 2. Empty dataset
    if df.empty:
        errors.append("Dataset contains no rows.")

    # 3. Missing values in critical columns
    null_counts = (
        df[REQUIRED_COLUMNS]
        .isna()
        .sum()
    )

    null_counts = null_counts[
        null_counts > 0
    ]

    if not null_counts.empty:
        errors.append(
            "Null values found: "
            f"{null_counts.to_dict()}"
        )

    # 4. Numeric values must be finite
    numeric_columns = [
        "current_delay",
        "minutes_to_departure",
    ]

    for column in numeric_columns:
        values = pd.to_numeric(
            df[column],
            errors="coerce",
        )

        invalid = (
            values.isna()
            | ~np.isfinite(values)
        )

        if invalid.any():
            errors.append(
                f"{column} contains "
                f"{invalid.sum()} invalid numeric values."
            )

    # 5. Travel direction must use our canonical values
    invalid_directions = (
        df.loc[
            ~df["travel_direction"].isin(
                VALID_DIRECTIONS
            ),
            "travel_direction",
        ]
        .dropna()
        .unique()
    )

    if len(invalid_directions) > 0:
        errors.append(
            "Unknown travel_direction values: "
            f"{invalid_directions.tolist()}"
        )

    # 6. Detect duplicate observations.
    #
    # A trip may legitimately appear several times in Realtime,
    # but not with the exact same prediction timestamp.
    duplicate_key = [
        "trip_id",
        "stop_id",
        "prediction_time",
    ]

    duplicate_count = (
        df.duplicated(
            subset=duplicate_key,
            keep=False,
        )
        .sum()
    )

    if duplicate_count > 0:
        errors.append(
            f"Found {duplicate_count} rows belonging "
            "to duplicate observations."
        )


    if errors:
        raise ValueError(
            f"{source_name} validation failed:\n- "
            + "\n- ".join(errors)
        )

    print(
        f"{source_name} validation passed "
        f"({len(df)} rows)."
    )

    return True