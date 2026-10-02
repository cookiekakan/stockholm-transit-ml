import json
import os
import sys
from pathlib import Path

import pandas as pd

collector_secrets = os.getenv("COLLECTOR_SECRETS")

if collector_secrets:
    secrets = json.loads(collector_secrets)

    for key in ("DATABASE_URL", "TRAFIKLAB_REALTIME_API_KEY"):
        value = secrets.get(key)

        if not value:
            raise RuntimeError(f"Missing {key} in COLLECTOR_SECRETS")

        os.environ[key] = value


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

    return len(observation_ids)


if __name__ == "__main__":
    main()