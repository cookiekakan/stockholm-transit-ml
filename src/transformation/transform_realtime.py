import argparse
import json
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]

SILVER_DIR = (
    PROJECT_ROOT
    / "data/silver/realtime"
)

STOCKHOLM_TZ = "Europe/Stockholm"


def parse_args():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        required=True,
        help="Path to Realtime raw JSON file.",
    )

    return parser.parse_args()


def stockholm_to_utc(series):
    """
    Trafiklab Realtime timestamps are local Stockholm
    timestamps without an explicit timezone offset.
    """

    timestamps = pd.to_datetime(
        series,
        errors="coerce",
    )

    return (
        timestamps
        .dt.tz_localize(
            STOCKHOLM_TZ,
            ambiguous="NaT",      # Safe handling of unsure time codes
            nonexistent="NaT",    # Safe handling of unsure time codes
        )
        .dt.tz_convert("UTC")
    )


def transform_realtime(raw_file):
    raw_file = Path(raw_file)

    if not raw_file.is_absolute():
        raw_file = PROJECT_ROOT / raw_file

    if not raw_file.exists():
        raise FileNotFoundError(
            f"Realtime raw file does not exist: {raw_file}"
        )

    print(f"Transforming: {raw_file}")

    with raw_file.open(
        "r",
        encoding="utf-8",
    ) as file:
        raw_data = json.load(file)

    departures = raw_data["data"]["departures"]

    records = []

    for departure in departures:
        route = departure["route"]

        if (
            route["transport_mode"] != "METRO"
            or route["designation"] != "19"
        ):
            continue

        records.append(
            {
                "trip_id": departure["trip"]["trip_id"],
                "start_date": departure["trip"]["start_date"],
                "stop_id": departure["stop"]["id"],
                "scheduled": departure["scheduled"],
                "realtime": departure["realtime"],
                "delay": departure["delay"],
                "direction": route["direction"],
                "line": route["designation"],
                "canceled": departure["canceled"],
                "is_realtime": departure.get("is_realtime"),
                "ingested_at": raw_data["ingested_at"],
                "source_timestamp": (raw_data["data"].get("timestamp")),
                "source": raw_data["source"],
            }
        )

    df = pd.DataFrame(records)

    if df.empty:
        print("No Line 19 metro departures found in Realtime snapshot. Sleeping until next run.")
        df = pd.DataFrame(columns=[
            "trip_id", "start_date", "stop_id", "scheduled", "realtime",
            "delay", "direction", "line", "canceled", "is_realtime",
            "ingested_at", "source_timestamp", "source"
        ])

    df["scheduled"] = stockholm_to_utc(
        df["scheduled"]
    )

    df["realtime"] = stockholm_to_utc(
        df["realtime"]
    )

    df["source_timestamp"] = stockholm_to_utc(
        df["source_timestamp"]
    )

    # ingested_at is created by our fetcher
    # with an explicit UTC timezone.
    df["ingested_at"] = pd.to_datetime(
        df["ingested_at"],
        errors="coerce",
        utc=True,
    )

    df["delay"] = pd.to_numeric(
        df["delay"],
        errors="coerce",
    )

    df["canceled"] = df["canceled"].astype(
        "boolean"
    )

    df["is_realtime"] = df["is_realtime"].astype("boolean")

    df["start_date"] = pd.to_datetime(
        df["start_date"],
        errors="coerce",
    ).dt.date

    SILVER_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_file = (
        SILVER_DIR
        / f"{raw_file.stem}.parquet"
    )

    df.to_parquet(
        output_file,
        index=False,
    )

    print(f"Silver rows: {len(df)}")
    print(f"Saved: {output_file}")

    return output_file


def main():
    args = parse_args()

    transform_realtime(
        args.input
    )


if __name__ == "__main__":
    main()