import sys
from pathlib import Path

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import src.api.app as api_app

client = TestClient(api_app.app)


def test_read_monitoring(monkeypatch):
    monkeypatch.setattr(
        api_app,
        "get_monitoring_daily_metrics",
        lambda limit=30: [
            {
                "service_date": "2026-09-30",
                "scored_trips": 15,
                "model_mae": 75.08,
                "naive_mae": 96.53,
                "bias": -50.33,
                "status": "OK",
                "calculated_at": "2026-10-01T10:33:20+00:00",
            }
        ],
    )

    monkeypatch.setattr(
        api_app,
        "get_realtime_ingest_status",
        lambda: {
            "status": "OK",
            "rows_last_24h": 3000,
            "last_ingested_at": "2026-10-01T11:00:00+00:00",
        },
    )

    monkeypatch.setattr(
        api_app,
        "get_latest_pipeline_run",
        lambda: {
            "run_id": 1,
            "pipeline_name": "realtime_pipeline",
            "status": "SUCCESS",
            "health_status": "HEALTHY",
        },
    )

    monkeypatch.setattr(
        api_app,
        "get_koda_pipeline_status",
        lambda: {
            "service_date": "2026-09-30",
            "status": "INCOMPLETE",
        },
    )

    response = client.get("/api/monitoring")

    assert response.status_code == 200

    data = response.json()

    assert data["model_status"] == "OK"
    assert data["latest"]["scored_trips"] == 15
    assert data["realtime_ingestion"]["status"] == "OK"
    assert data["realtime_pipeline"]["status"] == "SUCCESS"
    assert (
        data["realtime_pipeline"]["health_status"]
        == "HEALTHY"
    )
    assert data["koda_pipeline"]["status"] == "INCOMPLETE"
    assert len(data["history"]) == 1


def test_read_monitoring_without_model_metrics(
    monkeypatch,
):
    monkeypatch.setattr(
        api_app,
        "get_monitoring_daily_metrics",
        lambda limit=30: [],
    )

    monkeypatch.setattr(
        api_app,
        "get_realtime_ingest_status",
        lambda: {
            "status": "NO_DATA",
            "rows_last_24h": 0,
            "last_ingested_at": None,
        },
    )

    monkeypatch.setattr(
        api_app,
        "get_latest_pipeline_run",
        lambda: None,
    )

    monkeypatch.setattr(
        api_app,
        "get_koda_pipeline_status",
        lambda: {
            "status": "NO_DATA",
            "service_date": None,
        },
    )

    response = client.get("/api/monitoring")

    assert response.status_code == 200

    data = response.json()

    assert data["model_status"] == "NO_DATA"
    assert data["latest"] is None
    assert data["history"] == []
    assert data["realtime_pipeline"] is None