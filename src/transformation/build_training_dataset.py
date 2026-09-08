import argparse
from pathlib import Path

import pandas as pd


SILVER_DIR = Path("data/silver/koda")
OUTPUT_DIR = Path("data/gold/training")

PREDICTION_MINUTES = 5
PREDICTION_TOLERANCE_MINUTES = 0.5

def parse_args():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--date",
        required=True,
        help="Date in YYYY-MM-DD format",
    )

    return parser.parse_args()


def load_data(date):
    files = sorted(
        SILVER_DIR.glob(
            f"ragsved_line19_{date}_??.parquet"
        )
    )

    if not files:
        raise FileNotFoundError(
            f"No Silver files found for {date}"
        )

    print(f"Loading {len(files)} Silver files")

    dfs = [
        pd.read_parquet(file)
        for file in files
    ]

    df = pd.concat(
        dfs,
        ignore_index=True,
    )

    conflicts = (
        df.groupby(
            ["trip_id", "stop_id", "timestamp"]
        )["delay"]
        .nunique(dropna=False)
    )

    conflicts = conflicts[conflicts > 1]

    if not conflicts.empty:
        raise ValueError(
            f"Found {len(conflicts)} conflicting duplicate observations"
        )

    rows_before = len(df)

    df = df.drop_duplicates(
        subset=[
            "trip_id",
            "stop_id",
            "timestamp",
        ],
        keep="first",
    )

    print(
        f"Removed duplicates across Silver files: "
        f"{rows_before - len(df)}"
    )

    required_columns = {
        "trip_id",
        "stop_id",
        "timestamp",
        "scheduled_departure",
        "minutes_to_departure",
        "delay",
    }

    missing = required_columns - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}"
        )

    return df


def find_eligible_trips(df):
    trip_windows = (
        df.groupby("trip_id")["minutes_to_departure"]
        .agg(["min", "max"])
    )

    eligible = trip_windows[
        (trip_windows["max"] >= PREDICTION_MINUTES)
        & (trip_windows["min"] <= 0)
    ]

    return set(eligible.index)


def build_prediction_rows(df, eligible_ids):
    lower_bound = (
        PREDICTION_MINUTES
        - PREDICTION_TOLERANCE_MINUTES
    )

    upper_bound = (
        PREDICTION_MINUTES
        + PREDICTION_TOLERANCE_MINUTES
    )

    prediction_candidates = df[
        (df["trip_id"].isin(eligible_ids))
        & (
            df["minutes_to_departure"].between(
                lower_bound,
                upper_bound,
                inclusive="both",
            )
        )
    ].copy()

    prediction_candidates["distance_from_prediction_time"] = (
        prediction_candidates["minutes_to_departure"]
        - PREDICTION_MINUTES
    ).abs()

    prediction_rows = (
        prediction_candidates
        .sort_values("distance_from_prediction_time")
        .groupby("trip_id")
        .first()
        .reset_index()
    )

    dropped = len(eligible_ids) - len(prediction_rows)

    print(
        f"Eligible trips without observation "
        f"within prediction window: {dropped}"
    )

    return prediction_rows


def build_target_rows(df, eligible_ids):
    post_departure = df[
        (df["trip_id"].isin(eligible_ids))
        & (df["minutes_to_departure"] <= 0)
    ].copy()

    post_departure = post_departure.sort_values(
        ["trip_id", "timestamp"]
    )

    # Last observed delay is treated as the final outcome.
    final_values = (
        post_departure
        .groupby("trip_id")
        .tail(1)[["trip_id", "delay"]]
        .rename(columns={"delay": "final_delay"})
    )

    post_with_final = post_departure.merge(
        final_values,
        on="trip_id",
        how="left",
    )

    # First timestamp where the final value appears.
    target_rows = (
        post_with_final[
            post_with_final["delay"]
            == post_with_final["final_delay"]
        ]
        .sort_values("timestamp")
        .groupby("trip_id")
        .first()
        .reset_index()
    )

    return target_rows


def build_training_dataset(
    prediction_rows,
    target_rows,
):
    training_df = prediction_rows[
        [
            "trip_id",
            "stop_id",
            "timestamp",
            "scheduled_departure",
            "minutes_to_departure",
            "delay",
        ]
    ].rename(
        columns={
            "timestamp": "prediction_time",
            "delay": "current_delay",
        }
    )

    targets = target_rows[
        [
            "trip_id",
            "timestamp",
            "final_delay",
        ]
    ].rename(
        columns={
            "timestamp": "target_time",
        }
    )

    training_df = training_df.merge(
        targets,
        on="trip_id",
        how="inner",
    )

    training_df["target_minutes_after_departure"] = (
        (
            training_df["target_time"]
            - training_df["scheduled_departure"]
        ).dt.total_seconds()
        / 60
    )

    return training_df



def main():
    args = parse_args()
    date = args.date

    df = load_data(date)

    eligible_ids = find_eligible_trips(df)

    prediction_rows = build_prediction_rows(
        df,
        eligible_ids,
    )

    target_rows = build_target_rows(
        df,
        eligible_ids,
    )

    training_df = build_training_dataset(
        prediction_rows,
        target_rows,
    )

    training_df["service_date"] = date

    print(f"Source rows: {len(df)}")
    print(f"Source trips: {df['trip_id'].nunique()}")
    print(f"Eligible trips: {len(eligible_ids)}")
    print(f"Training rows: {len(training_df)}")

    print(
        training_df[
            [
                "trip_id",
                "minutes_to_departure",
                "current_delay",
                "final_delay",
                "target_minutes_after_departure",
            ]
        ].head()
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_file = (
        OUTPUT_DIR
        / f"ragsved_line19_training_{date}.parquet"
    )

    training_df.to_parquet(
        output_file,
        index=False,
    )

    print(f"Saved: {output_file}")


if __name__ == "__main__":
    main()