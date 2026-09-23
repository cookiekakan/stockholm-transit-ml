import os
from pathlib import Path

from fastapi import FastAPI
from huggingface_hub import hf_hub_download
from pydantic import BaseModel
import pickle

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

app = FastAPI(title="SL prediction API")

model = None

token = os.environ.get("HF_TOKEN")
if not token:
    raise RuntimeError("HF_TOKEN is missing in .env.")


REPO_ID = "oreponen/SL-transit-ML"
MODEL_FILENAME = "model.pkl"

class PredictRequest(BaseModel):
    current_delay: float
    minutes_to_departure: float
    scheduled_hour: int
    weekday: int
    travel_direction_code: int
    is_weekend: int

@app.on_event("startup")
def load_model():
    global model
    model_path = hf_hub_download(repo_id=REPO_ID, filename=MODEL_FILENAME, token=token)
    with open(model_path, "rb") as f:
        loaded = pickle.load(f)
    model = loaded["model"]


@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/predict")
def predict(request: PredictRequest):
    data = request.model_dump()

    features = [
        data["current_delay"],
        data["minutes_to_departure"],
        data["scheduled_hour"],
        data["weekday"],
        data["travel_direction_code"],
        data["is_weekend"]
    ]

    prediction = model.predict([features])

    result = float(prediction[0])

    return {"prediction": result}