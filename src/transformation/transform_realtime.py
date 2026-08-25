import json, pandas as pd
from pathlib import Path


RAW_DIR = Path("data/raw/realtime/")
SILVER_DIR = Path("data/silver/realtime")


def get_latest_raw_file():

    raw_files = list(RAW_DIR.glob("*.json"))

    if not raw_files:
        raise FileNotFoundError(f"No Json files found in {RAW_DIR}")

    latest_file = max(raw_files, key=lambda path: path.stat().st_mtime)

    return latest_file


def main():

    latest_file = get_latest_raw_file()

    print(f"Transforming: {latest_file}")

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
                    "ingested_at": raw_data["ingested_at"],
                    "source_timestamp": raw_data["data"].get("timestamp"),
                }
            )

    df = pd.DataFrame(metro_departures)

    if df.empty:
        raise ValueError("No metro departures found in raw snapshot")

    df["scheduled"] = pd.to_datetime(
        df["scheduled"],
        errors="coerce",
        utc=True
    )

    df["realtime"] = pd.to_datetime(
        df["realtime"],
        errors="coerce",
        utc=True
    )

    df["source_timestamp"] = pd.to_datetime(
        df["source_timestamp"],
        errors="coerce",
        utc=True
    )

    df["ingested_at"] = pd.to_datetime(
        df["ingested_at"],
        errors="coerce"
    )

    df["delay"] = pd.to_numeric(
        df["delay"],
        errors="coerce"
    )

    df["canceled"] = df["canceled"].astype("boolean")

    SILVER_DIR.mkdir(parents=True, exist_ok=True)

    output_file = SILVER_DIR / f"{latest_file.stem}.parquet"

    print(df.dtypes)

    df.to_parquet(output_file, index=False)

    print(f"Silver rows: {len(df)}")
    print(f"Saved: {output_file}")

if __name__ == "__main__":
    main()