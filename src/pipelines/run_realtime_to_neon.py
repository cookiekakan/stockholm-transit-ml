import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from src.ingestion.fetch_realtime import fetch_realtime
from src.storage.postgres import (
    create_tables,
    insert_realtime_observations,
)
from src.transformation.transform_realtime import transform_realtime


def main():
    print("Starting Realtime collector.")

    create_tables()

    raw_file = fetch_realtime()

    silver_file = transform_realtime(
        raw_file
    )

    df = pd.read_parquet(
        silver_file
    )

    observation_ids = insert_realtime_observations(
        df
    )

    print(
        f"Realtime collector finished. "
        f"Stored {len(observation_ids)} observations."
    )


if __name__ == "__main__":
    main()