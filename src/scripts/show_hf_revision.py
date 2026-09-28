import os
from pathlib import Path

from dotenv import load_dotenv
from huggingface_hub import HfApi

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


def require_env(name: str) -> str:
    value = os.environ.get(name)

    if not value:
        raise RuntimeError(
            f"{name} environment variable is missing."
        )

    return value


repo_id = require_env("HF_MODEL_REPO")
token = require_env("HF_TOKEN")

info = HfApi(token=token).model_info(repo_id)

print(f"HF model repo: {repo_id}")
print(f"Latest HF revision: {info.sha}")