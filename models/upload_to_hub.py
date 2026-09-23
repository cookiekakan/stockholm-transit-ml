import os
import sys
from pathlib import Path
import logging

import pandas as pd
from dotenv import load_dotenv
from huggingface_hub import HfApi, hf_hub_download
from huggingface_hub.errors import EntryNotFoundError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from models.read_metrics import load_training_metrics

load_dotenv(PROJECT_ROOT / ".env")

MODEL_PATH = PROJECT_ROOT/"models"/"model.pkl"
REPO_ID = "oreponen/SL-transit-ML"
PATH_IN_REPO = "model.pkl"
METRICS_PATH = PROJECT_ROOT / "models" / "training_metrics.csv"
METRICS_IN_REPO = "training_metrics.csv"
MODEL_CARD_PATH = PROJECT_ROOT / "models" / "README.md"

def download_previous_metrics():
    try: 
        previous_metrics_path = hf_hub_download(repo_id=REPO_ID, filename=METRICS_IN_REPO)
        previous_metrics= pd.read_csv(previous_metrics_path).iloc[0].to_dict()
    except EntryNotFoundError:
        return None
    return previous_metrics

def is_new_model_better(new_metrics, previous_metrics):
    if previous_metrics is None:
        return True
    new_mae = new_metrics['test_mae']
    previous_mae = previous_metrics['test_mae']
    if new_mae < previous_mae: #we should only accept lower mae
        return True
    else:
        return False


def upload_model(model_path: str = MODEL_PATH, repo_id: str = REPO_ID, path_in_repo: str = PATH_IN_REPO):
    token = os.environ.get("HF_TOKEN")
    if not token:
        raise RuntimeError("HF_TOKEN is missing in .env.")

    if not os.path.exists(model_path):
        raise FileNotFoundError(f"No model found at {model_path}")

    api = HfApi(token=token)
    api.upload_file(
        path_or_fileobj=model_path,
        path_in_repo=path_in_repo,
        repo_id=repo_id,
        repo_type="model",
    )
    print(f"Uploaded {model_path} to {repo_id} as {path_in_repo}")

def upload_model_if_better():
    previous_metrics = download_previous_metrics()
    new_metrics = load_training_metrics()
    new_is_better = is_new_model_better(new_metrics=new_metrics, previous_metrics=previous_metrics)
    if new_is_better:
        upload_model() #Upload the new model
        upload_model(model_path = METRICS_PATH, path_in_repo= METRICS_IN_REPO) #Upload the metrics csv file for the model
        upload_model(model_path = MODEL_CARD_PATH, path_in_repo="README.md")
    else: 
        print('Previous MAE is lower, the new model is not uploaded tp HF')

if __name__ == "__main__":

    upload_model_if_better()

    #verify by download
    path = hf_hub_download(repo_id=REPO_ID, filename=PATH_IN_REPO)
    print(f"Verified: downloaded back to {path}")