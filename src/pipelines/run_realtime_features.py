import sys
import time
from pathlib import Path

import pandas as pd

RETRY_WAIT_SECONDS = 30
MAX_WAIT_SECONDS = 6 * 60


PROJECT_ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(
    0,
    str(PROJECT_ROOT),
)


from src.features.build_features import (
    add_model_features,
    build_realtime_features,
    select_prediction_candidates,
)
from src.features.validate_features import (
    validate_features,
)
from src.ingestion.fetch_realtime import (
    fetch_realtime,
)
from src.storage.postgres import (
    create_tables,
    insert_live_features,
)
from src.transformation.transform_realtime import (
    transform_realtime,
)


def main():
    print("Starting Realtime feature pipeline.")
    print(f"Max wait time is {MAX_WAIT_SECONDS / 60:.0f} min.")

    create_tables()

    started_at = time.monotonic()

    while True:
        raw_file = fetch_realtime()

        silver_file = transform_realtime(
            raw_file
        )

        df = pd.read_parquet(
            silver_file
        )

        df = build_realtime_features(
            df
        )

        validate_features(
            df,
            source_name="Realtime",
        )

        df = add_model_features(
            df
        )

        candidates = select_prediction_candidates(
            df
        )

        if not candidates.empty:
            feature_ids = insert_live_features(
                candidates
            )

            print(
                "Prediction candidate found. "
                f"Feature IDs: {feature_ids}"
            )

            print(
                "Realtime feature pipeline finished."
            )

            return

        elapsed = time.monotonic() - started_at
        remaining = MAX_WAIT_SECONDS - elapsed

        if remaining <= 0:
            print(
                "No prediction candidate found "
                "within 6 minutes."
            )
            return

        print(
            "No candidate yet. "
            f"Retrying in {RETRY_WAIT_SECONDS} seconds..."
        )

        time.sleep(
            min(
                RETRY_WAIT_SECONDS,
                remaining,
            )
        )

if __name__ == "__main__":
    main()