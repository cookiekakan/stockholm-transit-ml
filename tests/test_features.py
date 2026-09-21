import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT))

from src.features.build_features import select_prediction_candidates
from src.features.validate_features import validate_features


def test_select_prediction_candidates():
    # Arrange

    df = pd.DataFrame(
        {
            "minutes_to_departure": [
                4.4, 
                4.5,
                5.0,
                5.5,
                5.6
            ]
        }
    )

    # Act
    result = select_prediction_candidates(df)

    # Assert
    assert result["minutes_to_departure"].tolist() == [
        4.5,
        5.0,
        5.5
    ]


def test_validate_features_rejects_missing_columns():
    df = pd.DataFrame(
        {
            "trip_id": ["trip_1"],
            "stop_id": ["stop_1"],
        }
    )

    with pytest.raises(ValueError):
        validate_features(
            df,
            source_name="test",
        )