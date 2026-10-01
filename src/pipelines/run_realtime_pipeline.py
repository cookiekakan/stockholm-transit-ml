import json
import os
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

# Cloud Run receives one combined Secret Manager secret.
collector_secrets = os.getenv("COLLECTOR_SECRETS")

if collector_secrets:
    secrets = json.loads(collector_secrets)

    for key in (
        "DATABASE_URL",
        "TRAFIKLAB_REALTIME_API_KEY",
    ):
        value = secrets.get(key)

        if not value:
            raise RuntimeError(
                f"Missing {key} in COLLECTOR_SECRETS"
            )

        os.environ[key] = value


from src.pipelines.run_realtime_live_features import (
    main as run_realtime_live_features,
)
from src.pipelines.run_realtime_to_neon import (
    main as run_realtime_collector,
)
from src.pipelines.run_trip_outcomes import (
    main as run_trip_outcomes,
)


def main():
    started = time.perf_counter()

    print("Starting realtime pipeline.")

    print()
    print("=== Realtime collector ===")
    run_realtime_collector()

    print()
    print("=== Live feature builder ===")
    run_realtime_live_features()

    print()
    print("=== Trip outcome finalizer ===")
    run_trip_outcomes()

    elapsed = time.perf_counter() - started

    print()
    print(
        f"Realtime pipeline finished in "
        f"{elapsed:.2f} seconds."
    )


if __name__ == "__main__":
    main()
