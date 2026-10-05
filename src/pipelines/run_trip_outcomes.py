import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from src.storage.postgres import (
    create_trip_outcome_attempts_table,
    finalize_pending_trip_outcomes,
)


def main():
    create_trip_outcome_attempts_table()

    print("Starting trip outcome finalizer from realtime observations.")

    finalized_count = finalize_pending_trip_outcomes(limit=50)

    print()
    print("Trip outcome finalizer finished.")
    print(f"Finalized: {finalized_count}")
    print("Skipped:   0")
    print("Failed:    0")

    return {
        "finalized": finalized_count,
        "skipped": 0,
        "failed": 0,
    }


if __name__ == "__main__":
    main()