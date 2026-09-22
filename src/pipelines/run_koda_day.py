import argparse
import shutil
import subprocess
import sys
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(PROJECT_ROOT))

from src.storage.postgres import (
    create_ingestion_day,
    upsert_koda_hour_status,
)

FETCH_STATIC_SCRIPT = (
    PROJECT_ROOT
    / "src/ingestion/fetch_koda_static.py"
)

FETCH_SCRIPT = PROJECT_ROOT / "src/ingestion/fetch_koda.py"
EXTRACT_SCRIPT = PROJECT_ROOT / "src/ingestion/extract_koda.py"
TRANSFORM_SCRIPT = PROJECT_ROOT / "src/transformation/transform_koda.py"
TRAINING_SCRIPT = (
    PROJECT_ROOT
    / "src/transformation/build_training_dataset.py"
)


MAX_RETRIES = 5
RETRY_WAIT_SECONDS = 30


def valid_date(value):
    try:
        date.fromisoformat(value)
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


def ensure_static_gtfs(date):

    static_root = (
        PROJECT_ROOT
        / "data/raw/koda/static"
    )

    archive_file = (
        static_root
        / f"sl_static_{date}.zip"
    )

    unpacked_dir = (
        static_root
        / "unpacked"
        / date
    )

    stops_files = list(
        unpacked_dir.rglob("stops.txt")
    )

    if stops_files:
        print(
            f"Static GTFS already exists for {date}"
        )
        return

    print(
        f"Static GTFS missing for {date}"
    )

    if not archive_file.exists():
        print("Fetching Static GTFS...")

        run_script(
            FETCH_STATIC_SCRIPT,
            date,
        )
    else:
        print(
            f"Static archive already exists: "
            f"{archive_file.name}"
        )

    unpacked_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("Extracting Static GTFS...")

    with zipfile.ZipFile(
        archive_file,
        "r",
    ) as zip_file:
        zip_file.extractall(
            unpacked_dir
        )

    stops_files = list(
        unpacked_dir.rglob("stops.txt")
    )

    if not stops_files:
        raise FileNotFoundError(
            "Static GTFS extraction finished, "
            "but stops.txt could not be found"
        )

    print(
        f"Static GTFS ready for {date}"
    )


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

    create_ingestion_day(date)

    ensure_static_gtfs(date)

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

            silver_rows = len(
                pd.read_parquet(silver_file)
            )

            status = (
                "empty"
                if silver_rows == 0
                else "complete"
            )

            upsert_koda_hour_status(
                date,
                hour,
                status,
                silver_rows=silver_rows,
            )

            cleanup_unpacked_hour(
                date,
                hour,
            )

            continue

        try:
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

            silver_rows = len(
                pd.read_parquet(silver_file)
            )

            status = (
                "empty"
                if silver_rows == 0
                else "complete"
            )

            upsert_koda_hour_status(
                date,
                hour,
                status,
                silver_rows=silver_rows,
            )

        except subprocess.CalledProcessError as exc:
            print()
            print(
                f"WARNING: Could not process "
                f"{date} hour {hour:02d}"
            )
            print(f"{type(exc).__name__}: {exc}")

            if exc.returncode == 2:
                status = "unavailable"

                print(
                    "KoDa reports that source data "
                    "does not exist for this hour."
                )
            else:
                status = "failed"

                print(
                    "Technical processing failure. "
                    "This hour should be retried later."
                )

            upsert_koda_hour_status(
                date,
                hour,
                status,
                error_message=str(exc),
            )

        except FileNotFoundError as exc:
            print()
            print(
                f"WARNING: Could not process "
                f"{date} hour {hour:02d}"
            )
            print(f"{type(exc).__name__}: {exc}")
            print(
                "Technical processing failure. "
                "This hour should be retried later."
            )

            upsert_koda_hour_status(
                date,
                hour,
                "failed",
                error_message=str(exc),
            )

        finally:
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