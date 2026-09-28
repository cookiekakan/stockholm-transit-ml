import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT))

from src.api.app import app

client = TestClient(app)

@pytest.mark.parametrize("field, bad_value", [
    ("weekday", "abc"),
    ("current_delay", "abc"),
])
def test_reject_invalid_input(field, bad_value):
    payload = {
    "trip_id": "pytest_invalid_input",
    "current_delay": 120,
    "minutes_to_departure": 5,
    "scheduled_hour": 15,
    "weekday": 4,
    "is_weekend": 0,
    "travel_direction_code": 1,
}
    payload[field] = bad_value
    response = client.post("/predict", json=payload)
    assert response.status_code == 422