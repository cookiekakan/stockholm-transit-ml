import os
from pathlib import Path

import requests
from dotenv import load_dotenv


load_dotenv()

API_KEY = os.getenv("TRAFIKLAB_KODA_API_KEY")

BASE_URL = "https://api.koda.trafiklab.se/KoDa/api/v2/gtfs-static/sl"

DATE = "2026-08-20"

RAW_DIR = Path("data/raw/koda/static")


def main():
    if not API_KEY:
        raise ValueError("TRAFIKLAB_KODA_API_KEY is missing")

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    output_file = RAW_DIR / f"sl_static_{DATE}.zip"

    params = {
        "date": DATE,
        "key": API_KEY,
    }

    print(f"Downloading SL static GTFS for {DATE}...")

    response = requests.get(
        BASE_URL,
        params=params,
        stream=True,
        timeout=60,
    )

    response.raise_for_status()

    with output_file.open("wb") as file:
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            if chunk:
                file.write(chunk)

    print(f"Saved: {output_file}")


if __name__ == "__main__":
    main()