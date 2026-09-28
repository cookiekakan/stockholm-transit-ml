#/predict accepterar en giltig POST-request och kraschar inte
#statuskoden blir 200 vid giltig input
#värdet i "prediction" är exakt det som modellens .predict()-metod returnerar

import sys
from pathlib import Path

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import src.api.app as app_module
from src.api.app import app


def test_predict_returns_numeric_prediction(monkeypatch):
    class FakeModel:
        def predict(self, X):
            return [120.0]

    saved = []

    def fake_insert_prediction(**kwargs):
        saved.append(kwargs)  # ingen databas, vi sparar bara anropet

    monkeypatch.setattr(app_module, "model", FakeModel())
    monkeypatch.setattr(app_module, "insert_prediction", fake_insert_prediction)

    client = TestClient(app)

    payload = {
        "trip_id": "test_valid_prediction",
        "current_delay": 120,
        "minutes_to_departure": 5,
        "scheduled_hour": 15,
        "weekday": 4,
        "is_weekend": 0,
        "travel_direction_code": 1,
    }

    response = client.post("/predict", json=payload)

    assert response.status_code == 200

    body = response.json()
    assert body["prediction"] == 120

    # extra: predict ska ha försökt spara exakt en rad med rätt värden
    assert len(saved) == 1
    assert saved[0]["trip_id"] == "test_valid_prediction"
    assert saved[0]["predicted_delay"] == 120.0