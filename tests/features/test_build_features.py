import pandas as pd
import pytest

from src.features.build_features import build_koda_features


def make_koda_df(stop_id="9022001001711001"):
    """Small helper that builds a minimal valid KoDa-style DataFrame.

    Only the columns build_koda_features actually requires are included,
    so each test stays focused on what it's checking.
    """
    return pd.DataFrame(
        {
            "trip_id": ["trip-1"],
            "stop_id": [stop_id],
            "prediction_time": ["2026-01-05 10:00:00+00:00"],
            "scheduled_departure": ["2026-01-05 10:05:00+00:00"],
            "current_delay": [30.0],
            "service_date": ["2026-01-05"],
        }
    )


def test_build_koda_features_maps_known_stop_to_travel_direction():
    df = make_koda_df(stop_id="9022001001711001")

    result = build_koda_features(df)

    assert result.loc[0, "travel_direction"] == "towards_city"


def test_build_koda_features_computes_minutes_to_departure():
    df = make_koda_df()

    result = build_koda_features(df)

    # scheduled_departure is 5 minutes after prediction_time in make_koda_df.
    assert result.loc[0, "minutes_to_departure"] == pytest.approx(5.0)


def test_build_koda_features_raises_on_unknown_stop_id():
    df = make_koda_df(stop_id="does-not-exist")

    with pytest.raises(ValueError, match="Unknown KoDa stop_id"):
        build_koda_features(df)


def test_build_koda_features_raises_on_missing_required_column():
    df = make_koda_df().drop(columns=["current_delay"])

    with pytest.raises(ValueError, match="Missing required KoDa columns"):
        build_koda_features(df)
