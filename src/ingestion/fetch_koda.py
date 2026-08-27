import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv


load_dotenv()

API_KEY = os.getenv("TRAFIKLAB_KODA_API_KEY")

BASE_URL = (
    "https://api.koda.trafiklab.se/KoDa/api/v2/"
    "gtfs-rt/sl/TripUpdates"
)

RAW_DIR = Path("data/raw/koda")

DATE = "2026-08-20"
HOUR = 8


def main():
    if not API_KEY:
        raise ValueError("TRAFIKLAB_KODA_API_KEY is missing, add to .env")

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    output_file = RAW_DIR / f"sl_tripupdates_{DATE}_{HOUR:02d}.7z"

    params = {
        "date": DATE,
        "hour": HOUR,
        "key": API_KEY,
    }

    while True:
        print(f"Requesting KoDa archive for {DATE} hour {HOUR:02d}...")

        response = requests.get(
            BASE_URL,
            params=params,
            stream=True,
            timeout=60,
        )

        if response.status_code == 202:
            print("Archive is being prepared. Waiting 30 seconds...")
            time.sleep(30)
            continue

        response.raise_for_status()

        with output_file.open("wb") as file:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    file.write(chunk)

        print(f"Saved: {output_file}")
        break


if __name__ == "__main__":
    main()