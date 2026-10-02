import json
import os
import sys
import time
from pathlib import Path

import psycopg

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

    git_commit = os.getenv(
        "GIT_COMMIT",
        "unknown",
    )

    container_image = os.getenv(
        "CONTAINER_IMAGE",
        "unknown",
    )

    run_id = None

    observations_stored = 0
    live_features_stored = 0
    outcomes = {
        "finalized": 0,
        "skipped": 0,
        "failed": 0,
    }

    try:
        create_pipeline_runs_table()

        run_id = start_pipeline_run(
            "realtime_pipeline",
            git_commit=git_commit,
            container_image=container_image,
        )

    except (psycopg.Error, RuntimeError) as exc:
        print(
            "WARNING: Could not start pipeline monitoring: "
            f"{type(exc).__name__}: {exc}",
            file=sys.stderr,
        )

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

        if run_id is not None:
            try:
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
            except (psycopg.Error, RuntimeError) as exc:
                print(
                    "WARNING: Could not finish pipeline monitoring: "
                    f"{type(exc).__name__}: {exc}",
                    file=sys.stderr,
                )

        print()
        print(
            f"Realtime pipeline finished in "
            f"{elapsed:.2f} seconds."
        )

    except (psycopg.Error, RuntimeError) as exc:
        elapsed = (
            time.perf_counter()
            - started
        )

        if run_id is not None:
            try:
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
            except (psycopg.Error, RuntimeError) as monitoring_exc:
                print(
                    "WARNING: Could not record pipeline failure: "
                    f"{type(monitoring_exc).__name__}: "
                    f"{monitoring_exc}",
                    file=sys.stderr,
                )

        raise


if __name__ == "__main__":
    main()
