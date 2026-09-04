import argparse, subprocess, sys
from datetime import datetime, timedelta
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DAY_SCRIPT = (
    PROJECT_ROOT
    / "src/pipelines/run_koda_day.py"
)

CORPUS_SCRIPT = (
    PROJECT_ROOT
    / "src/transformation/build_training_corpus.py"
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

        run_script(
            DAY_SCRIPT,
            "--date",
            date,
        )

        current_date += timedelta(days=1)

    print()
    print("=" * 60)
    print("Building multi-day training corpus")
    print("=" * 60)

    run_script(
        CORPUS_SCRIPT,
        "--start-date",
        start_date.strftime("%Y-%m-%d"),
        "--end-date",
        end_date.strftime("%Y-%m-%d"),
    )

    start_date_str = start_date.strftime("%Y-%m-%d")
    end_date_str = end_date.strftime("%Y-%m-%d")

    corpus_file = (
        PROJECT_ROOT
        / "data/gold/training/datasets"
        / (
            f"ragsved_line19_training_"
            f"{start_date_str}_to_{end_date_str}.parquet"
        )
    )

    if not corpus_file.exists():
        raise FileNotFoundError(
            f"Training corpus was not created: {corpus_file}"
        )

    print()
    print("Finished KoDa date range")

    run_script(
        LOAD_FEATURES_SCRIPT,
        "--input",
        corpus_file.relative_to(PROJECT_ROOT),
    )

if __name__ == "__main__":
    main()