from datetime import UTC, datetime, timedelta

from src.storage.postgres import calculate_pipeline_health

NOW = datetime(
    2026,
    10,
    2,
    12,
    0,
    tzinfo=UTC,
)


def test_successful_recent_pipeline_is_healthy():
    health, age = calculate_pipeline_health(
        "SUCCESS",
        NOW - timedelta(minutes=5),
        now=NOW,
    )

    assert health == "HEALTHY"
    assert age == 300


def test_successful_old_pipeline_is_stale():
    health, age = calculate_pipeline_health(
        "SUCCESS",
        NOW - timedelta(minutes=20),
        now=NOW,
    )

    assert health == "STALE"
    assert age == 1200


def test_partial_pipeline_is_warning():
    health, _ = calculate_pipeline_health(
        "PARTIAL",
        NOW - timedelta(minutes=5),
        now=NOW,
    )

    assert health == "WARNING"


def test_failed_pipeline_is_failed():
    health, _ = calculate_pipeline_health(
        "FAILED",
        NOW - timedelta(minutes=30),
        now=NOW,
    )

    assert health == "FAILED"
