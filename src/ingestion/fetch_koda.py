import argparse
import os
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

MAX_RETRIES = 5
RETRY_WAIT_SECONDS = 30

PREPARATION_POLL_SECONDS = 30
MAX_PREPARATION_WAIT_SECONDS = 15 * 60

load_dotenv()

API_KEY = os.getenv("TRAFIKLAB_KODA_API_KEY")

BASE_URL = (
    "https://api.koda.trafiklab.se/KoDa/api/v2/"
    "gtfs-rt/sl/TripUpdates"
)

RAW_DIR = Path("data/raw/koda")


def parse_args():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--date",
        required=True,
        help="Date in YYYY-MM-DD format",
    )

    parser.add_argument(
        "--hour",
        type=int,
        choices=range(24),
        help="Hour from 0 to 23",
    )

    return parser.parse_args()


def main():
    if not API_KEY:
        raise ValueError("TRAFIKLAB_KODA_API_KEY is missing, add to .env")

    args = parse_args()

    date = args.date
    hour = args.hour    

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    output_file = RAW_DIR / f"sl_tripupdates_{date}_{hour:02d}.7z"

    params = {
        "date": date,
        "hour": f"{hour:02d}",
        "key": API_KEY,
    }

    attempt = 0

    preparation_started = None

    while True:
        print(f"Requesting KoDa archive for {date} hour {hour:02d}...")

        try:
            response = requests.get(
                BASE_URL,
                params=params,
                stream=True,
                timeout=(10, 180),
            )

        except (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
        ) as error:
            attempt += 1

            if attempt >= MAX_RETRIES:
                print(
                    f"Request failed after "
                    f"{MAX_RETRIES} attempts."
                )
                raise

            print(f"Temporary network error: {error}")
            print(
                f"Retrying in "
                f"{RETRY_WAIT_SECONDS} seconds..."
            )

            time.sleep(RETRY_WAIT_SECONDS)
            continue

        if response.status_code == 202:
            if preparation_started is None:
                preparation_started = time.monotonic()

            elapsed = time.monotonic() - preparation_started

            if elapsed >= MAX_PREPARATION_WAIT_SECONDS:
                raise TimeoutError(
                    "KoDa archive was still being prepared after "
                    f"{MAX_PREPARATION_WAIT_SECONDS // 60} minutes."
                )

            print(
                "Archive is being prepared. "
                f"Waiting {PREPARATION_POLL_SECONDS} seconds..."
            )

            time.sleep(PREPARATION_POLL_SECONDS)
            continue

        if (
            response.status_code == 400
            and "does not exist" in response.text
        ):
            print(
                f"KoDa data unavailable for "
                f"{date} hour {hour:02d}: "
                f"{response.text}",
                file=sys.stderr,
            )
            sys.exit(2)

        if not response.ok:
            print(
                f"KoDa error response: {response.text}",
                file=sys.stderr,
            )

        response.raise_for_status()

        with output_file.open("wb") as file:
            for chunk in response.iter_content(
                chunk_size=1024 * 1024
            ):
                if chunk:
                    file.write(chunk)

        print(f"Saved: {output_file}")
        break


if __name__ == "__main__":
    try:
        main()
    except TimeoutError as exc:
        print(
            f"ERROR: {exc}",
            file=sys.stderr,
        )
        sys.exit(3)