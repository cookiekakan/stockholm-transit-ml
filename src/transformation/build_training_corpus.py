import argparse
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd


GOLD_DIR = Path("data/gold/training")
DATASET_DIR = GOLD_DIR / "datasets"


def valid_date(value):
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError(
            "Date must use YYYY-MM-DD format"
        )

    return value


def parse_args():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--start-date",
        required=True,
        type=valid_date,
        help="First date in YYYY-MM-DD format",
    )

    parser.add_argument(
        "--end-date",
        required=True,
        type=valid_date,
        help="Last date in YYYY-MM-DD format",
    )

    return parser.parse_args()


def get_dates(start_date, end_date):
    start = datetime.strptime(start_date, "%Y-%m-%d")
    end = datetime.strptime(end_date, "%Y-%m-%d")

    if start > end:
        raise ValueError(
            "--start-date must be before or equal to --end-date"
        )

    current = start
    dates = []

    while current <= end:
        dates.append(current.strftime("%Y-%m-%d"))
        current += timedelta(days=1)

    return dates


def load_daily_dataset(date):
    file = (
        GOLD_DIR
        / f"ragsved_line19_training_{date}.parquet"
    )

    if not file.exists():
        raise FileNotFoundError(
            f"Missing daily Gold dataset: {file}"
        )

    df = pd.read_parquet(file)

    # Older Gold files may not contain service_date yet.
    if "service_date" not in df.columns:
        df["service_date"] = date

    return df


def main():
    args = parse_args()

    dates = get_dates(
        args.start_date,
        args.end_date,
    )

    print(f"Loading {len(dates)} daily Gold datasets")

    dfs = []

    for date in dates:
        df = load_daily_dataset(date)

        print(
            f"{date}: "
            f"{len(df)} training rows"
        )

        dfs.append(df)

    dataset = pd.concat(
        dfs,
        ignore_index=True,
    )

    key_columns = [
        "service_date",
        "trip_id",
        "stop_id",
    ]

    duplicates = dataset.duplicated(
        subset=key_columns,
        keep=False,
    )

    if duplicates.any():
        raise ValueError(
            f"Found {duplicates.sum()} duplicate "
            f"training rows across days"
        )

    dataset["service_date"] = pd.to_datetime(
        dataset["service_date"]
    )

    dataset = dataset.sort_values(
        [
            "service_date",
            "prediction_time",
        ]
    ).reset_index(drop=True)

    DATASET_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_file = (
        DATASET_DIR
        / (
            f"ragsved_line19_training_"
            f"{args.start_date}_to_{args.end_date}.parquet"
        )
    )

    dataset.to_parquet(
        output_file,
        index=False,
    )

    print()
    print(f"Days: {len(dates)}")
    print(f"Training rows: {len(dataset)}")
    print(f"Unique trips: {dataset['trip_id'].nunique()}")
    print(f"Saved: {output_file}")


if __name__ == "__main__":
    main()