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
from src.storage.postgres import (
    create_pipeline_runs_table,
    finish_pipeline_run,
    start_pipeline_run,
)


def main():
    started = time.perf_counter()

    create_pipeline_runs_table()

    run_id = start_pipeline_run(
        "realtime_pipeline"
    )

    observations_stored = 0
    live_features_stored = 0
    outcomes = {
        "finalized": 0,
        "skipped": 0,
        "failed": 0,
    }

    print("Starting realtime pipeline.")

    try:
        print()
        print("=== Realtime collector ===")
        observations_stored = (
            run_realtime_collector()
        )

        print()
        print("=== Live feature builder ===")
        live_features_stored = (
            run_realtime_live_features()
        )

        print()
        print("=== Trip outcome finalizer ===")
        outcomes = run_trip_outcomes()

        elapsed = (
            time.perf_counter()
            - started
        )

        status = (
            "PARTIAL"
            if outcomes["failed"] > 0
            else "SUCCESS"
        )

        finish_pipeline_run(
            run_id,
            status=status,
            runtime_seconds=elapsed,
            observations_stored=observations_stored,
            live_features_stored=live_features_stored,
            outcomes_finalized=outcomes["finalized"],
            outcomes_skipped=outcomes["skipped"],
            outcomes_failed=outcomes["failed"],
        )

        print()
        print(
            f"Realtime pipeline finished in "
            f"{elapsed:.2f} seconds."
        )

    except Exception as exc:
        elapsed = (
            time.perf_counter()
            - started
        )

        finish_pipeline_run(
            run_id,
            status="FAILED",
            runtime_seconds=elapsed,
            observations_stored=observations_stored,
            live_features_stored=live_features_stored,
            outcomes_finalized=outcomes["finalized"],
            outcomes_skipped=outcomes["skipped"],
            outcomes_failed=outcomes["failed"],
            error_message=(
                f"{type(exc).__name__}: {exc}"
            ),
        )

        raise


if __name__ == "__main__":
    main()
