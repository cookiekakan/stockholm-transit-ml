import argparse
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

MAX_RETRIES = 5
RETRY_WAIT_SECONDS = 30


load_dotenv()

API_KEY = os.getenv("TRAFIKLAB_KODA_API_KEY")

BASE_URL = "https://api.koda.trafiklab.se/KoDa/api/v2/gtfs-static/sl"

RAW_DIR = Path("data/raw/koda/static")


def parse_args():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--date",
        required=True,
        help="Date in YYYY-MM-DD format",
    )

    return parser.parse_args()



def main():
    args = parse_args()
    date = args.date

    if not API_KEY:
        raise ValueError(
            "TRAFIKLAB_KODA_API_KEY is missing"
        )

    RAW_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_file = (
        RAW_DIR
        / f"sl_static_{date}.zip"
    )

    temp_file = (
        RAW_DIR
        / f"sl_static_{date}.zip.part"
    )

    params = {
        "date": date,
        "key": API_KEY,
    }

    for attempt in range(1, MAX_RETRIES + 1):
        print(
            f"Downloading SL static GTFS for {date} "
            f"(attempt {attempt}/{MAX_RETRIES})..."
        )

        try:
            response = requests.get(
                BASE_URL,
                params=params,
                stream=True,
                timeout=(10, 180),
            )

            # Server-side problem -> retry
            if response.status_code >= 500:
                print(
                    f"KoDa server error: "
                    f"{response.status_code}"
                )

                if attempt < MAX_RETRIES:
                    print(
                        f"Retrying in "
                        f"{RETRY_WAIT_SECONDS} seconds..."
                    )

                    time.sleep(
                        RETRY_WAIT_SECONDS
                    )

                    continue

            # Other HTTP errors, for example 400/404
            response.raise_for_status()

            with temp_file.open("wb") as file:
                for chunk in response.iter_content(
                    chunk_size=1024 * 1024
                ):
                    if chunk:
                        file.write(chunk)

            temp_file.replace(
                output_file
            )

            print(
                f"Saved: {output_file}"
            )

            return

        except requests.exceptions.RequestException as exc:
            if temp_file.exists():
                temp_file.unlink()

            print(
                f"Request failed: {exc}"
            )

            if attempt == MAX_RETRIES:
                raise

            print(
                f"Retrying in "
                f"{RETRY_WAIT_SECONDS} seconds..."
            )

            time.sleep(
                RETRY_WAIT_SECONDS
            )


if __name__ == "__main__":
    main()