import os
import pickle
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from huggingface_hub import HfApi, hf_hub_download
from pydantic import BaseModel

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

from src.features.build_features import MODEL_FEATURES
from src.storage.prediction_table import insert_prediction

app = FastAPI(title="SL prediction API")

model = None
model_version = None

token = os.environ.get("HF_TOKEN")
if not token:
    raise RuntimeError("HF_TOKEN is missing in .env.")


REPO_ID = "oreponen/SL-transit-ML"
MODEL_FILENAME = "model.pkl"

class PredictRequest(BaseModel):
    trip_id: str
    current_delay: float
    minutes_to_departure: float
    scheduled_hour: int
    weekday: int
    is_weekend: int
    travel_direction_code: int
    

@app.on_event("startup")
def load_model():
    global model, model_version
    info = HfApi(token=token).model_info(REPO_ID)
    model_version = info.sha
    model_path = hf_hub_download(repo_id=REPO_ID, filename=MODEL_FILENAME, token=token, revision=model_version)
    with open(model_path, "rb") as f:
        loaded = pickle.load(f)
    model = loaded["model"]


@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/predict")
def predict(request: PredictRequest):
    data = request.model_dump()

    features = [data[name] for name in MODEL_FEATURES]

    prediction = model.predict([features])

    result = float(prediction[0])

    insert_prediction(
        trip_id=data["trip_id"],
        features=data,
        predicted_delay=result,
        model_version=model_version,
    )

    return {"prediction": result}
