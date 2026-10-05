import sys
from pathlib import Path

import requests

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))


from src.ingestion.fetch_trip_details import fetch_trip_details
from src.storage.postgres import (
    create_trip_outcome_attempts_table,
    get_pending_trip_outcomes,
    insert_trip_outcomes,
    record_failed_trip_outcome,
)
from src.transformation.transform_trip_outcome import (
    transform_trip_outcome,
)


def main():
    create_trip_outcome_attempts_table()

    print("Starting trip outcome finalizer.")

    pending = get_pending_trip_outcomes(limit=10)

    if pending.empty:
        print("No pending trip outcomes.")
        return {
            "finalized": 0,
            "skipped": 0,
            "failed": 0,
        }

    print(f"Pending trips: {len(pending)}")

    finalized = 0
    skipped = 0
    failed = 0

    for row in pending.itertuples(index=False):
        trip_id = str(row.trip_id)
        start_date = str(row.start_date)

        print()
        print(
            f"Processing trip {trip_id} "
            f"for {start_date}..."
        )

        try:
            raw_file = fetch_trip_details(
                trip_id=trip_id,
                start_date=start_date,
            )

            outcome_df = transform_trip_outcome(
                raw_file
            )

            if outcome_df is None:
                skipped += 1
                continue

            insert_trip_outcomes(
                outcome_df
            )

            finalized += 1

        except (
            requests.RequestException,
            ValueError,
            KeyError,
        ) as exc:
            failed += 1

            record_failed_trip_outcome(
                trip_id, start_date, str(row.stop_id), f"{type(exc).__name__}: {exc}"
            )

            print(
                f"Failed trip {trip_id}: "
                f"{type(exc).__name__}: {exc}"
            )

    print()
    print("Trip outcome finalizer finished.")
    print(f"Finalized: {finalized}")
    print(f"Skipped:   {skipped}")
    print(f"Failed:    {failed}")

    return {
        "finalized": finalized,
        "skipped": skipped,
        "failed": failed,
    }


if __name__ == "__main__":
    main()
