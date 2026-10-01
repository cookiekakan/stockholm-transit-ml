import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.pipelines.monitor_predictions import calculate_metrics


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
