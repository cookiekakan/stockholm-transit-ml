import argparse, subprocess, sys, shutil
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

FETCH_SCRIPT = PROJECT_ROOT / "src/ingestion/fetch_koda.py"
EXTRACT_SCRIPT = PROJECT_ROOT / "src/ingestion/extract_koda.py"
TRANSFORM_SCRIPT = PROJECT_ROOT / "src/transformation/transform_koda.py"
TRAINING_SCRIPT = (
    PROJECT_ROOT
    / "src/transformation/build_training_dataset.py"
)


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
        "--date",
        required=True,
        type=valid_date,
        help="Date in YYYY-MM-DD format",
    )

    parser.add_argument(
        "--start-hour",
        type=int,
        choices=range(24),
        default=0,
        help="First hour to process",
    )

    parser.add_argument(
        "--end-hour",
        type=int,
        choices=range(24),
        default=23,
        help="Last hour to process",
    )

    return parser.parse_args()


def run_script(script, date, hour=None):
    command = [
        sys.executable,
        str(script),
        "--date",
        date,
    ]

    if hour is not None:
        command.extend(
            [
                "--hour",
                str(hour),
            ]
        )

    print()
    print("Running:", " ".join(command))

    subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        check=True,
    )

def cleanup_unpacked_hour(date, hour):
    unpacked_dir = (
        PROJECT_ROOT
        / "data/raw/koda/unpacked"
        / f"{date}_{hour:02d}"
    )

    if unpacked_dir.exists():
        shutil.rmtree(unpacked_dir)

        print(
            f"Removed unpacked data: {unpacked_dir}"
        )


def main():
    args = parse_args()

    date = args.date
    start_hour = args.start_hour
    end_hour = args.end_hour

    if start_hour > end_hour:
        raise ValueError(
            "--start-hour must be before or equal to --end-hour"
        )

    static_dir = (
        PROJECT_ROOT
        / "data/raw/koda/static/unpacked"
        / date
    )

    if not static_dir.exists():
        raise FileNotFoundError(
            f"Static GTFS data not found: {static_dir}"
        )

    for hour in range(start_hour, end_hour + 1):
        silver_file = (
            PROJECT_ROOT
            / "data/silver/koda"
            / f"ragsved_line19_{date}_{hour:02d}.parquet"
        )

        archive_file = (
            PROJECT_ROOT
            / "data/raw/koda"
            / f"sl_tripupdates_{date}_{hour:02d}.7z"
        )

        print()
        print("=" * 60)
        print(f"Processing {date} hour {hour:02d}")
        print("=" * 60)

        if silver_file.exists():
            print(
                f"Silver already exists, skipping hour {hour:02d}"
            )

            cleanup_unpacked_hour(
                    date,
                    hour,
                )

            continue

        if not archive_file.exists():
            run_script(
                FETCH_SCRIPT,
                date,
                hour,
            )
        else:
            print(
                f"Archive already exists: {archive_file.name}"
            )

        run_script(
            EXTRACT_SCRIPT,
            date,
            hour,
        )

        run_script(
            TRANSFORM_SCRIPT,
            date,
            hour,
        )

        if not silver_file.exists():
            raise FileNotFoundError(
                f"Transform finished but Silver file was not created: "
                f"{silver_file}"
            )

        cleanup_unpacked_hour(
            date,
            hour,
        )

    print()
    print("=" * 60)
    print("Building training dataset")
    print("=" * 60)

    run_script(
        TRAINING_SCRIPT,
        date,
    )

    print()
    print(f"Finished KoDa pipeline for {date}")


if __name__ == "__main__":
    main()