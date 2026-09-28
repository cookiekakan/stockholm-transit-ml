#/predict accepterar en giltig POST-request och kraschar inte
#statuskoden blir 200 vid giltig input
#värdet i "prediction" är exakt det som modellens .predict()-metod returnerar

import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

token = os.environ.get("HF_TOKEN")
if not token:
    raise RuntimeError("HF_TOKEN is missing in .env.")

import src.api.app as app_module
from src.api.app import app  # justera importvägen om din app ligger annorlunda


def test_predict_returns_numeric_prediction():
    class FakeModel:
        def predict(self, X):
            return [120.0] 

    app_module.model = FakeModel()  # ersätt riktig modell

    client = TestClient(app)

    payload = {
        "trip_id": "test_valid_prediction",
        "current_delay": 120,
        "minutes_to_departure": 5,
        "scheduled_hour": 15,
        "weekday": 4,
        "is_weekend": 0,
        "travel_direction_code": 1
    }

    response = client.post("/predict", json=payload)

    assert response.status_code == 200

    body = response.json()
    assert body["prediction"] == 120