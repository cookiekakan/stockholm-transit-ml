#/predict accepterar en giltig POST-request och kraschar inte
#statuskoden blir 200 vid giltig input
#värdet i "prediction" är exakt det som modellens .predict()-metod returnerar

import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient

#Fake  token så att importen av app.py inte kraschar i CI utan .env
os.environ.setdefault("HF_TOKEN", "test-token")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import src.api.app as app_module
from src.api.app import app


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
        "travel_direction_code": 1,
    }

    response = client.post("/predict", json=payload)

    assert response.status_code == 200

    body = response.json()
    assert body["prediction"] == 120