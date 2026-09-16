import pandas as pd
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
METRICS_PATH = PROJECT_ROOT / "models" / "training_metrics.csv"
FEATURE_IMPORTANCE_PATH = PROJECT_ROOT / "models" / "feature_importance.csv"
MODEL_CARD_PATH = PROJECT_ROOT / "models" / "README.md"


def load_training_metrics():
    """Read the single run row from training_metrics.csv as a dict."""
    metrics_dict = pd.read_csv(METRICS_PATH).iloc[0].to_dict()
    return metrics_dict


def load_feature_importance():
    """Read feature_importance.csv as a list of {'feature', 'importance'} dicts."""
    return pd.read_csv(FEATURE_IMPORTANCE_PATH).to_dict(orient="records")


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
- **Training data:** `historical_features` table (Trafiklab KoDa), loaded via
  `load_training_data()` in `src/storage/postgres.py`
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
| MAE | {metrics['test_mae']:.2f} | {metrics['baseline_mae']:.2f} |
| RMSE | {metrics['test_rmse']:.2f} | {metrics['baseline_rmse']:.2f} |
| R^2 | {metrics['test_r2']:.4f} | -- |

## Feature importance

| Feature | Importance |
|---|---|
{feature_rows}

## Limitations

- Small dataset at time of training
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


if __name__ == "__main__":
    metrics = load_training_metrics()
    feature_importance = load_feature_importance()
    card_text = generate_model_card_text(metrics, feature_importance)
    card_path = save_model_card(card_text)
    print(card_text)

    # To push the card to the Hugging Face repo, reuse the existing upload
    # function from upload_to_hub.py (it already takes model_path/path_in_repo
    # as parameters, so no new upload logic is needed):
    #
    # from upload_to_hub import upload_model
    # upload_model(model_path=card_path, path_in_repo="README.md")
