import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path

import requests
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")


API_KEY = os.getenv("TRAFIKLAB_REALTIME_API_KEY")

AREA_ID = "740021713"  # Rågsved

URL = (
    f"https://realtime-api.trafiklab.se/"
    f"v1/departures/{AREA_ID}"
)

RAW_DIR = PROJECT_ROOT / "data/raw/realtime"


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

logger = logging.getLogger(__name__)


def fetch_realtime():
    if not API_KEY:
        raise ValueError(
            "TRAFIKLAB_REALTIME_API_KEY is missing"
        )

    response = requests.get(
        URL,
        params={
            "key": API_KEY,
        },
        timeout=30,
    )

    response.raise_for_status()

    data = response.json()

    ingested_at = datetime.now(
        UTC
    )

    ingestion_record = {
        "ingested_at": ingested_at.isoformat(
            timespec="seconds"
        ),
        "source": "realtime",
        "area_id": AREA_ID,
        "data": data,
    }

    RAW_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    timestamp = ingested_at.strftime(
        "%Y%m%d_%H%M%S"
    )

    output_path = (
        RAW_DIR
        / f"ragsved_data_{timestamp}.json"
    )

    with output_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            ingestion_record,
            file,
            ensure_ascii=False,
            indent=2,
        )

    logger.info(
        "Saved ID:%s-data to %s",
        AREA_ID,
        output_path,
    )

    return output_path


def main():
    fetch_realtime()


if __name__ == "__main__":
    main()