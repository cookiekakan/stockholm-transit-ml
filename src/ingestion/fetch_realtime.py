import os, requests, json, time, logging
from dotenv import load_dotenv
from datetime import datetime
from pathlib import Path


load_dotenv()


API_KEY = os.getenv("TRAFIKLAB_REALTIME_API_KEY")

#URL_STOPS = "https://realtime-api.trafiklab.se/v1/stops/name/Rågsved" # Query search for stop info

AREA_ID = "740021713" # Rågsved
URL = f"https://realtime-api.trafiklab.se/v1/departures/{AREA_ID}"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

logger = logging.getLogger(__name__)

def main():
    response = requests.get(
        URL,
        params={
            "key":API_KEY
            },
        timeout=30
    )

    response.raise_for_status()

    data = response.json()
    # departures = data["departures"]
    # metro_departures = []

    # for departures in departures:
    #     if departures["route"]["transport_mode"] == "METRO":
    #         metro_departures.append(departures)

    ingestion_record = {
        "ingested_at": datetime.now().isoformat(timespec="seconds"),
        "source": "trafiklab_realtime",
        "area_id": AREA_ID,
        "data": data,
    }

    RAW_DIR = Path("data/raw/realtime")
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = RAW_DIR / f"ragsved_data_{timestamp}.json"

    with output_path.open("w", encoding="utf-8") as file:
        json.dump(ingestion_record, file, ensure_ascii=False, indent=2)

    logger.info(f"Saved ID:{AREA_ID}-data to {output_path}")

if __name__ == "__main__":
    main()