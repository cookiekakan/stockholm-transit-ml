import argparse, subprocess, sys
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(PROJECT_ROOT))

from src.storage.postgres import (
    create_tables,
    is_koda_day_finalized,
)

DAY_SCRIPT = (
    PROJECT_ROOT
    / "src/pipelines/run_koda_day.py"
)

LOAD_FEATURES_SCRIPT = (
    PROJECT_ROOT
    / "src/pipelines/load_koda_features.py"
)


def valid_date(value):
    try:
        return datetime.strptime(
            value,
            "%Y-%m-%d",
        )
    except ValueError:
        raise argparse.ArgumentTypeError(
            "Date must use YYYY-MM-DD format"
        )


def parse_args():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--start-date",
        required=True,
        type=valid_date,
    )

    parser.add_argument(
        "--end-date",
        required=True,
        type=valid_date,
    )

    return parser.parse_args()


def run_script(script, *args):
    command = [
        sys.executable,
        str(script),
        *[str(arg) for arg in args],
    ]

    print()
    print("Running:", " ".join(command))

    subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        check=True,
    )


def main():
    args = parse_args()

    create_tables()

    start_date = args.start_date
    end_date = args.end_date

    if start_date > end_date:
        raise ValueError(
            "--start-date must be before or equal to --end-date"
        )

    current_date = start_date

    while current_date <= end_date:
        date = current_date.strftime("%Y-%m-%d")

        print()
        print("=" * 60)
        print(f"Processing day {date}")
        print("=" * 60)

        if is_koda_day_finalized(date):
            print(
                f"{date} already has all 24 hours complete "
                "in the database. Skipping day."
            )

            current_date += timedelta(days=1)
            continue

        run_script(
            DAY_SCRIPT,
            "--date",
            date,
        )

        daily_gold_file = (
            PROJECT_ROOT
            / "data/gold/training"
            / f"ragsved_line19_training_{date}.parquet"
        )

        if not daily_gold_file.exists():
            raise FileNotFoundError(
                f"Daily Gold was not created: {daily_gold_file}"
            )

        run_script(
            LOAD_FEATURES_SCRIPT,
            "--input",
            daily_gold_file.relative_to(PROJECT_ROOT),
        )

        current_date += timedelta(days=1)

    print()
    print("Finished KoDa date range")

if __name__ == "__main__":
    main()