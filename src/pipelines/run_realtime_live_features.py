import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from src.features.build_features import (
    add_model_features,
    build_realtime_features,
    select_closest_realtime_candidates,
)
from src.features.validate_features import (
    validate_features,
)
from src.storage.postgres import (
    get_realtime_observations_for_live_features,
    insert_live_features,
)


def main():
    print("Starting realtime live feature builder.")

    observations = (
        get_realtime_observations_for_live_features()
    )

    if observations.empty:
        print(
            "No eligible realtime observations "
            "for live features."
        )
        return 0

    print(
        f"Eligible realtime observations: "
        f"{len(observations)}"
    )

    features = build_realtime_features(
        observations
    )

    validate_features(
        features,
        source_name="Realtime observations",
    )

    features = add_model_features(
        features
    )

    candidates = (
        select_closest_realtime_candidates(
            features
        )
    )

    if candidates.empty:
        print(
            "No realtime prediction candidates found."
        )
        return 0

    feature_ids = insert_live_features(
        candidates
    )

    print(
        f"Realtime live feature builder finished. "
        f"Stored {len(feature_ids)} feature rows."
    )

    return len(feature_ids)


if __name__ == "__main__":
    main()