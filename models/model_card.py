import sys
from pathlib import Path

## Add project root to sys.path so models/ imports work when this file is
## imported from outside its own directory (e.g. from src/pipelines/).
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
from models.read_metrics import load_feature_importance, load_training_metrics

METRICS_PATH = PROJECT_ROOT / "models" / "training_metrics.csv"
FEATURE_IMPORTANCE_PATH = PROJECT_ROOT / "models" / "feature_importance.csv"
MODEL_CARD_PATH = PROJECT_ROOT / "models" / "README.md"

def generate_model_card_text(metrics, feature_importance):
    """Build the Hugging Face model card markdown from training metrics and feature importances."""
    feature_rows = "\n".join(
        f"| {row['feature']} | {row['importance']:.4f} |"
        for row in feature_importance
    )

    return f"""---
language: en
license: unknown
tags:
  - tabular-regression
  - scikit-learn
  - random-forest
  - public-transit
metrics:
  - mae
  - rmse
  - r2
---

# SL Transit Delay Prediction Model

Predicts delay (in seconds) for an upcoming Stockholm metro departure,
trained on historical Trafiklab KoDa data for line 19 at Ragsved.

## Model description

- **Algorithm:** RandomForestRegressor (scikit-learn), 500 trees
- **Task:** Regression -- predict `final_delay` from live/scheduling features
- **Training data:** `historical_features` table (Trafiklab KoDa)
- **Train/test split:** chronological by `service_date`, ~80% train / ~20% test
  (prevents same-day leakage)

## Training data

| | |
|---|---|
| Train rows | {metrics['n_train']} |
| Train range | {metrics['train_min']} to {metrics['train_max']} |
| Test rows | {metrics['n_test']} |
| Test range | {metrics['test_min']} to {metrics['test_max']} |

## Evaluation results

| Metric | Model | Baseline (predict = current_delay) |
|---|---|---|
| MAE (seconds) | {metrics['test_mae']:.2f} | {metrics['baseline_mae']:.2f} |
| RMSE (seconds) | {metrics['test_rmse']:.2f} | {metrics['baseline_rmse']:.2f} |
| R^2 | {metrics['test_r2']:.4f} | -- |

## Feature importance

| Feature | Importance |
|---|---|
{feature_rows}

## Limitations

- Does not yet clearly beat the naive baseline (predict = current_delay)
- Covers only line 19 at Ragsved -- not validated on other stations/lines

## Training run

Generated automatically from `training_metrics.csv`.
Run timestamp: {metrics['run_timestamp']}
"""


def save_model_card(text, path=MODEL_CARD_PATH):
    """Write the model card markdown to disk (default: models/README.md)."""
    path.write_text(text, encoding="utf-8")
    print(f"Model card written to {path}")
    return path

def generate_model_card_md():
    metrics = load_training_metrics()
    feature_importance = load_feature_importance()
    card_text = generate_model_card_text(metrics, feature_importance)
    save_model_card(card_text)
    # upload_model(model_path=card_path, path_in_repo="README.md")


if __name__ == "__main__":
    generate_model_card_md()


