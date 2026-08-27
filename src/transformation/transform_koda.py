from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from google.transit import gtfs_realtime_pb2



DATE = "2026-08-20"
HOUR = "08"

STATIC_ROOT = Path(
    f"data/raw/koda/static/unpacked/{DATE}"
)

PB_DIR = Path(
    f"data/raw/koda/unpacked/{DATE}_{HOUR}/"
    f"sl/TripUpdates/2026/08/20/{HOUR}"
)

OUTPUT_DIR = Path("data/silver/koda")

def parse_gtfs_datetime(service_date, gtfs_time):
    hours, minutes, seconds = map(
        int,
        gtfs_time.split(":"),
    )

    base_date = datetime.strptime(
        service_date,
        "%Y-%m-%d",
    ).replace(
        tzinfo=ZoneInfo("Europe/Stockholm")
    )

    return base_date + timedelta(
        hours=hours,
        minutes=minutes,
        seconds=seconds,
    )


def find_gtfs_dir():
    stops_files = list(STATIC_ROOT.rglob("stops.txt"))

    if not stops_files:
        raise FileNotFoundError(
            f"Could not find stops.txt under {STATIC_ROOT}"
        )

    return stops_files[0].parent


def load_static_data(gtfs_dir):
    stops = pd.read_csv(
        gtfs_dir / "stops.txt",
        dtype={"stop_id": str},
    )

    routes = pd.read_csv(
        gtfs_dir / "routes.txt",
        dtype={"route_id": str},
    )

    trips = pd.read_csv(
        gtfs_dir / "trips.txt",
        dtype={
            "trip_id": str,
            "route_id": str,
        },
    )

    stop_times = pd.read_csv(
        gtfs_dir / "stop_times.txt",
        dtype={
            "trip_id": str,
            "stop_id": str,
        },
    )

    return stops, routes, trips, stop_times


def get_line_19_data(stops, routes, trips, stop_times):
    ragsved = stops[
        stops["stop_name"].str.contains(
            "Rågsved",
            case=False,
            na=False,
        )
    ]

    route_19 = routes[
        routes["route_short_name"].astype(str) == "19"
    ]

    route_ids = set(route_19["route_id"])

    line_19_trips = trips[
        trips["route_id"].isin(route_ids)
    ]

    line_19_trip_ids = set(line_19_trips["trip_id"])

    line_19_stop_times = stop_times[
        stop_times["trip_id"].isin(line_19_trip_ids)
    ]

    ragsved_stop_ids = set(ragsved["stop_id"])

    line_19_ragsved = line_19_stop_times[
        line_19_stop_times["stop_id"].isin(
            ragsved_stop_ids
        )
    ]

    schedule = line_19_ragsved[
    [
        "trip_id",
        "stop_id",
        "departure_time",
    ]
    ].copy()

    schedule["scheduled_departure"] = (
        schedule["departure_time"].apply(
            lambda value: parse_gtfs_datetime(
                DATE,
                value,
            )
        )
    )

    metro_ragsved_stop_ids = set(
        line_19_ragsved["stop_id"]
    )

    return line_19_trip_ids, metro_ragsved_stop_ids, schedule


def transform_realtime(
    line_19_trip_ids,
    ragsved_stop_ids,
):
    pb_files = sorted(PB_DIR.glob("*.pb"))

    if not pb_files:
        raise FileNotFoundError(
            f"No protobuf files found in {PB_DIR}"
        )

    records = []

    for pb_file in pb_files:
        feed = gtfs_realtime_pb2.FeedMessage()

        with pb_file.open("rb") as file:
            feed.ParseFromString(file.read())

        for entity in feed.entity:
            if not entity.HasField("trip_update"):
                continue

            trip_update = entity.trip_update
            trip_id = trip_update.trip.trip_id

            if trip_id not in line_19_trip_ids:
                continue

            for stop_update in trip_update.stop_time_update:
                if stop_update.stop_id not in ragsved_stop_ids:
                    continue

                delay = None

                if (
                    stop_update.HasField("departure")
                    and stop_update.departure.HasField("delay")
                ):
                    delay = stop_update.departure.delay

                elif (
                    stop_update.HasField("arrival")
                    and stop_update.arrival.HasField("delay")
                ):
                    delay = stop_update.arrival.delay

                records.append(
                    {
                        "trip_id": trip_id,
                        "stop_id": stop_update.stop_id,
                        "timestamp": feed.header.timestamp,
                        "delay": delay,
                    }
                )

    df = pd.DataFrame(records)

    if df.empty:
        raise ValueError(
            "No Line 19 updates found for Rågsved"
        )

    df["timestamp"] = pd.to_datetime(
        df["timestamp"],
        unit="s",
        utc=True,
    )

    rows_before = len(df)

    df = df.drop_duplicates(
        subset=[
            "trip_id",
            "stop_id",
            "timestamp",
        ],
        keep="first",
    )

    print(
        f"Removed duplicate observations: "
        f"{rows_before - len(df)}"
    )

    df = df.sort_values(
        ["trip_id", "timestamp"]
    )

    return df


def main():
    gtfs_dir = find_gtfs_dir()

    print(f"Static GTFS: {gtfs_dir}")
    print(f"Realtime GTFS: {PB_DIR}")

    stops, routes, trips, stop_times = load_static_data(
        gtfs_dir
    )

    line_19_trip_ids, ragsved_stop_ids, schedule = (
        get_line_19_data(
            stops,
            routes,
            trips,
            stop_times,
        )
    )

    print(
        f"Rågsved Line 19 stop IDs: "
        f"{ragsved_stop_ids}"
    )

    df = transform_realtime(
        line_19_trip_ids,
        ragsved_stop_ids,
    )

    df = df.merge(
        schedule[
            [
                "trip_id",
                "stop_id",
                "scheduled_departure",
            ]
        ],
        on=["trip_id", "stop_id"],
        how="left",
    )

    df["minutes_to_departure"] = (
        (
            df["scheduled_departure"]
            - df["timestamp"]
        ).dt.total_seconds()
        / 60
    )    

    print(f"Rows: {len(df)}")
    print(f"Unique trips: {df['trip_id'].nunique()}")
    print(df["delay"].describe())  

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_file = (
        OUTPUT_DIR
        / f"ragsved_line19_{DATE}_{HOUR}.parquet"
    )

    df.to_parquet(
        output_file,
        index=False,
    )

    print(f"Saved: {output_file}")


if __name__ == "__main__":
    main()