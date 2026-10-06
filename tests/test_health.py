import sys
from pathlib import Path

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT))

from src.api.app import app

client = TestClient(app)

def test_read_health():
    response = client.get("/health")
    assert response.status_code == 200

    assert response.json() == {
        "status": "ok",
        "model_repo": "test-repo",
        "model_revision": "test-revision",
        "code_version": "unknown",

    }