import json
import os
from datetime import UTC, datetime
from pathlib import Path

import requests
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data/raw/realtime/trips"

load_dotenv(PROJECT_ROOT / ".env")

API_URL = "https://realtime-api.trafiklab.se/v1/trips"


def fetch_trip_details(trip_id, start_date):
    api_key = os.getenv("TRAFIKLAB_REALTIME_API_KEY")

    if not api_key:
        raise RuntimeError(
            "TRAFIKLAB_REALTIME_API_KEY is missing."
        )

    url = f"{API_URL}/{trip_id}/{start_date}"

    response = requests.get(
        url,
        params={"key": api_key},
        timeout=30,
    )
    response.raise_for_status()

    data = response.json()

    ingested_at = datetime.now(UTC)

    output = {
        "source": "trafiklab_trips",
        "ingested_at": ingested_at.isoformat(),
        "trip_id": str(trip_id),
        "start_date": str(start_date),
        "data": data,
    }

    RAW_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = ingested_at.strftime(
        "%Y%m%dT%H%M%SZ"
    )

    output_file = (
        RAW_DIR
        / f"trip_{trip_id}_{start_date}_{timestamp}.json"
    )

    with output_file.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            output,
            file,
            ensure_ascii=False,
            indent=2,
        )

    print(
        f"Fetched trip {trip_id} "
        f"for {start_date}."
    )
    print(f"Saved: {output_file}")

    return output_file