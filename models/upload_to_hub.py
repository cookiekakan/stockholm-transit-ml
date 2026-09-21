import os
from pathlib import Path

from dotenv import load_dotenv
from huggingface_hub import HfApi, hf_hub_download

PROJECT_ROOT = Path(__file__).resolve().parents[1]

load_dotenv(PROJECT_ROOT / ".env")

MODEL_PATH = PROJECT_ROOT/"models"/"model.pkl"
REPO_ID = "oreponen/SL-transit-ML"
PATH_IN_REPO = "model.pkl"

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


if __name__ == "__main__":
    upload_model()

    #verify by download
    path = hf_hub_download(repo_id=REPO_ID, filename=PATH_IN_REPO)
    print(f"Verified: downloaded back to {path}")