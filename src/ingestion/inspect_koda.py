from pathlib import Path

from google.transit import gtfs_realtime_pb2


PB_DIR = Path(
    "data/raw/koda/unpacked/2026-08-20_08/"
    "sl/TripUpdates/2026/08/20/08"
)

pb_files = sorted(PB_DIR.glob("*.pb"))

if not pb_files:
    raise FileNotFoundError(f"No .pb files found in {PB_DIR}")

pb_file = pb_files[0]


def main():
    feed = gtfs_realtime_pb2.FeedMessage()

    with pb_file.open("rb") as file:
        feed.ParseFromString(file.read())

    print(f"Entities: {len(feed.entity)}")

    for entity in feed.entity[:3]:
        print(entity)


if __name__ == "__main__":
    main()