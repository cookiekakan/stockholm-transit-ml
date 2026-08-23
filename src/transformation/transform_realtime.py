import json
from pathlib import Path


RAW_DIR = Path("data/raw/realtime/")


def main():

    raw_files = list(RAW_DIR.glob("*.json"))
    latest_file = max(raw_files, key=lambda path: path.stat().st_mtime)

    with latest_file.open("r", encoding="utf-8") as file:
        raw_data = json.load(file)

    departures = raw_data["data"]["departures"]

    metro_departures = []

    for departure in departures:
        if departure["route"]["transport_mode"] == "METRO":
            metro_departures.append(
                {
                    "trip_id": departure["trip"]["trip_id"],
                    "stop_id": departure["stop"]["id"],
                    "scheduled": departure["scheduled"],
                    "realtime": departure["realtime"],
                    "delay": departure["delay"],
                    "direction": departure["route"]["direction"],
                    "line": departure["route"]["designation"],
                    "canceled": departure["canceled"],
                }
            )
            
    print(f"Transforming: {latest_file}")

if __name__ == "__main__":
    main()