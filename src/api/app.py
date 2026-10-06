import asyncio
import os
import pickle
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from huggingface_hub import hf_hub_download
from pydantic import BaseModel

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

from src.features.build_features import MODEL_FEATURES
from src.storage.postgres import (
    get_koda_pipeline_status,
    get_latest_live_features,
    get_latest_pipeline_run,
    get_monitoring_daily_metrics,
    get_realtime_ingest_status,
)
from src.storage.prediction_table import (
    create_table as create_prediction_table,
)
from src.storage.prediction_table import (
    insert_prediction,
)

FRONTEND_DIR = PROJECT_ROOT / "frontend"
STATIC_DIR = FRONTEND_DIR / "static"


def require_env(name: str) -> str:
    value = os.environ.get(name)

    if not value:
        raise RuntimeError(
            f"{name} environment variable is missing."
        )

    return value


REPO_ID = require_env("HF_MODEL_REPO")
MODEL_REVISION = require_env("MODEL_REVISION")
HF_TOKEN = require_env("HF_TOKEN")

MODEL_FILENAME = "model.pkl"

model = None
model_version = MODEL_REVISION
code_version = os.getenv("RENDER_GIT_COMMIT", "unknown")


class PredictRequest(BaseModel):
    trip_id: str
    current_delay: float
    minutes_to_departure: float
    scheduled_hour: int
    weekday: int
    is_weekend: int
    travel_direction_code: int
    service_date: date


class LivePredictRequest(BaseModel):
    travel_direction_code: int


def load_model_from_hf():
    model_path = hf_hub_download(
        repo_id=REPO_ID,
        filename=MODEL_FILENAME,
        revision=MODEL_REVISION,
        token=HF_TOKEN,
    )

    with open(model_path, "rb") as f:
        loaded = pickle.load(f)

    return loaded["model"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    global model

    print()
    print(f"Loading model revision: {MODEL_REVISION}")
    print(
        "NOTE: MODEL_REVISION is pinned. "
        "If a new model has been uploaded to Hugging Face, "
        "verify that this revision is still the intended one."
    )
    print()

    await asyncio.to_thread(
        create_prediction_table
    )

    model = await asyncio.to_thread(
        load_model_from_hf
    )

    yield


app = FastAPI(
    title="SL prediction API",
    lifespan=lifespan,
)


app.mount(
    "/static",
    StaticFiles(directory=STATIC_DIR),
    name="static",
)


@app.get("/")
def frontend():
    return FileResponse(
        FRONTEND_DIR / "index.html"
    )


@app.get("/monitoring")
def monitoring_frontend():
    return FileResponse(
        FRONTEND_DIR / "monitoring.html"
    )

@app.get("/health")
def health():
    return {
        "status": "ok",
        "model_repo": REPO_ID,
        "model_revision": model_version,
        "code_version": code_version,
    }


@app.get("/api/monitoring")
def monitoring():
    metrics = get_monitoring_daily_metrics(
        limit=30
    )

    realtime_ingestion = (
        get_realtime_ingest_status()
    )

    realtime_pipeline = (
        get_latest_pipeline_run()
    )

    koda_pipeline = (
        get_koda_pipeline_status()
    )

    if not metrics:
        return {
            "model_status": "NO_DATA",
            "latest": None,
            "history": [],
            "realtime_ingestion": realtime_ingestion,
            "realtime_pipeline": realtime_pipeline,
            "koda_pipeline": koda_pipeline,
        }

    latest = metrics[0]

    return {
        "model_status": latest["status"],
        "latest": latest,
        "history": list(
            reversed(metrics)
        ),
        "realtime_ingestion": realtime_ingestion,
        "realtime_pipeline": realtime_pipeline,
        "koda_pipeline": koda_pipeline,
    }


@app.post("/predict")
def predict(request: PredictRequest):
    if model is None:
        raise HTTPException(
            status_code=503,
            detail="Model is not loaded.",
        )

    data = request.model_dump()

    features = [
        data[name]
        for name in MODEL_FEATURES
    ]

    prediction = model.predict([features])
    result = float(prediction[0])

    insert_prediction(
        trip_id=data["trip_id"],
        features=data,
        predicted_delay=result,
        model_version=model_version,
        code_version=code_version
    )

    return {
        "prediction": result
    }


@app.post("/predict/live")
def predict_live(request: LivePredictRequest):
    if model is None:
        raise HTTPException(
            status_code=503,
            detail="Model is not loaded.",
        )

    data = get_latest_live_features(
        request.travel_direction_code
    )

    if data is None:
        raise HTTPException(
            status_code=404,
            detail="No live data found for this direction.",
        )

    features = [
        data[name]
        for name in MODEL_FEATURES
    ]

    prediction = model.predict([features])
    result = float(prediction[0])

    # TODO: live_features is only filled when run_realtime_features.py
    # is run manually, so the row can be old. Show prediction_time so
    # the age of the data is visible.
    insert_prediction(
        trip_id=data["trip_id"],
        features=data,
        predicted_delay=result,
        model_version=model_version,
        code_version=code_version
    )

    return {
        "prediction": result,
        "trip_id": data["trip_id"],
        "scheduled_departure": data["scheduled_departure"],
        "prediction_time": data["prediction_time"],
    }
