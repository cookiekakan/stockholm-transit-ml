import argparse
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from google.transit import gtfs_realtime_pb2


OUTPUT_DIR = Path("data/silver/koda")


def parse_args():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--date",
        required=True,
        help="Date in YYYY-MM-DD format",
    )

    parser.add_argument(
        "--hour",
        type=int,
        choices=range(24),
        help="Hour from 0 to 23",
    )

    return parser.parse_args()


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


def find_gtfs_dir(static_root):
    stops_files = list(static_root.rglob("stops.txt"))

    if not stops_files:
        raise FileNotFoundError(
            f"Could not find stops.txt under {static_root}"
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


def get_line_19_data(stops, routes, trips, stop_times, service_date):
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
                service_date,
                value,
            )
        )
    )

    metro_ragsved_stop_ids = set(
        line_19_ragsved["stop_id"]
    )

    return line_19_trip_ids, metro_ragsved_stop_ids, schedule


def transform_koda_realtime(
    line_19_trip_ids,
    ragsved_stop_ids,
    pb_dir
):
    pb_files = sorted(pb_dir.glob("*.pb"))

    if not pb_files:
        raise FileNotFoundError(
            f"No protobuf files found in {pb_dir}"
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
        print(
            "No Line 19 updates found for Rågsved "
            "during this hour."
        )

        return pd.DataFrame(
            columns=[
                "trip_id",
                "stop_id",
                "timestamp",
                "delay",
            ]
        )

    df["timestamp"] = pd.to_datetime(
        df["timestamp"],
        unit="s",
        utc=True,
    )

    rows_before = len(df)

    conflicts = (
        df.groupby(
            ["trip_id", "stop_id", "timestamp"]
        )["delay"]
        .nunique(dropna=False)
    )

    conflicts = conflicts[conflicts > 1]

    if not conflicts.empty:
        raise ValueError(
            f"Found {len(conflicts)} conflicting duplicate observations"
        )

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

    args = parse_args()

    date = args.date
    hour = args.hour

    static_root = Path(
        f"data/raw/koda/static/unpacked/{date}"
    )

    pb_dir = Path(
        f"data/raw/koda/unpacked/{date}_{hour:02d}/"
        f"sl/TripUpdates/"
        f"{date[:4]}/{date[5:7]}/{date[8:10]}/{hour:02d}"
    )

    gtfs_dir = find_gtfs_dir(static_root)

    print(f"Static GTFS: {gtfs_dir}")
    print(f"Realtime GTFS: {pb_dir}")

    stops, routes, trips, stop_times = load_static_data(
        gtfs_dir
    )

    line_19_trip_ids, ragsved_stop_ids, schedule = (
        get_line_19_data(
            stops,
            routes,
            trips,
            stop_times,
            date
        )
    )

    print(
        f"Rågsved Line 19 stop IDs: "
        f"{ragsved_stop_ids}"
    )

    df = transform_koda_realtime(
        line_19_trip_ids,
        ragsved_stop_ids,
        pb_dir
    )

    if df.empty:
        OUTPUT_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        output_file = (
            OUTPUT_DIR
            / f"ragsved_line19_{date}_{hour:02d}.parquet"
        )

        empty_df = pd.DataFrame(
            {
                "trip_id": pd.Series(dtype="object"),
                "stop_id": pd.Series(dtype="object"),
                "timestamp": pd.Series(
                    dtype="datetime64[ns, UTC]"
                ),
                "delay": pd.Series(dtype="float64"),
                "scheduled_departure": pd.Series(
                    dtype="datetime64[ns, Europe/Stockholm]"
                ),
                "minutes_to_departure": pd.Series(
                    dtype="float64"
                ),
            }
        )

        empty_df.to_parquet(
            output_file,
            index=False,
        )

        print(
            f"No relevant observations. "
            f"Saved empty Silver partition: {output_file}"
        )

        return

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
        / f"ragsved_line19_{date}_{hour:02d}.parquet"
    )

    df.to_parquet(
        output_file,
        index=False,
    )

    print(f"Saved: {output_file}")


if __name__ == "__main__":
    main()