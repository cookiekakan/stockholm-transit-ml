import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.pipelines import monitor_predictions
from src.pipelines.monitor_predictions import (
    calculate_daily_metrics,
    calculate_metrics,
)


def test_calculate_metrics_no_data():
    metrics = calculate_metrics([])

    assert metrics["n"] == 0
    assert metrics["model_mae"] is None
    assert metrics["naive_mae"] is None
    assert metrics["bias"] is None
    assert metrics["status"] == "NO_DATA"


def test_calculate_metrics_insufficient_data():
    rows = [
        {"error": 10, "naive_error": 20},
        {"error": -20, "naive_error": -30},
        {"error": 30, "naive_error": 40},
        {"error": -40, "naive_error": -50},
    ]

    metrics = calculate_metrics(rows)

    assert metrics["n"] == 4
    assert metrics["status"] == "INSUFFICIENT_DATA"


def test_calculate_metrics_ok():
    rows = [
        {"error": 10, "naive_error": 40},
        {"error": -20, "naive_error": -40},
        {"error": 30, "naive_error": 40},
        {"error": -40, "naive_error": -40},
        {"error": 50, "naive_error": 40},
    ]

    metrics = calculate_metrics(rows)

    assert metrics["n"] == 5
    assert metrics["model_mae"] == 30
    assert metrics["naive_mae"] == 40
    assert metrics["bias"] == 6
    assert metrics["status"] == "OK"


def test_calculate_metrics_degraded():
    rows = [
        {"error": 100, "naive_error": 20},
        {"error": -100, "naive_error": -20},
        {"error": 100, "naive_error": 20},
        {"error": -100, "naive_error": -20},
        {"error": 100, "naive_error": 20},
    ]

    metrics = calculate_metrics(rows)

    assert metrics["n"] == 5
    assert metrics["model_mae"] == 100
    assert metrics["naive_mae"] == 20
    assert metrics["status"] == "DEGRADED"

def test_calculate_daily_metrics_groups_by_service_date():
    rows = [
        {
            "service_date": "2026-09-29",
            "error": 10,
            "naive_error": 20,
        },
        {
            "service_date": "2026-09-29",
            "error": -20,
            "naive_error": -30,
        },
        {
            "service_date": "2026-09-30",
            "error": 5,
            "naive_error": 15,
        },
    ]

    metrics = calculate_daily_metrics(rows)

    assert len(metrics) == 2

    assert metrics[0]["service_date"] == "2026-09-29"
    assert metrics[0]["n"] == 2

    assert metrics[1]["service_date"] == "2026-09-30"
    assert metrics[1]["n"] == 1


def test_calculate_daily_metrics_empty():
    assert calculate_daily_metrics([]) == []


def test_main_handles_no_scored_trips(
    monkeypatch,
    capsys,
):
    class DummyConnection:
        def __enter__(self):
            return object()

        def __exit__(
            self,
            exc_type,
            exc_value,
            traceback,
        ):
            return False

    monkeypatch.setattr(
        monitor_predictions,
        "get_connection",
        lambda: DummyConnection(),
    )

    monkeypatch.setattr(
        monitor_predictions,
        "create_table",
        lambda conn: None,
    )

    monkeypatch.setattr(
        monitor_predictions,
        "create_daily_metrics_table",
        lambda conn: None,
    )

    monkeypatch.setattr(
        monitor_predictions,
        "score",
        lambda conn: [],
    )

    monkeypatch.setattr(
        monitor_predictions,
        "store",
        lambda conn, rows: 0,
    )

    monkeypatch.setattr(
        monitor_predictions,
        "store_daily_metrics",
        lambda conn, metrics: 0,
    )

    monitor_predictions.main()

    output = capsys.readouterr().out

    assert "No scored trips" in output