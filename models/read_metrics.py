from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
METRICS_PATH = PROJECT_ROOT / "models" / "training_metrics.csv"
FEATURE_IMPORTANCE_PATH = PROJECT_ROOT / "models" / "feature_importance.csv"

def load_training_metrics():
    """Read the single run row from training_metrics.csv as a dict."""
    metrics_dict = pd.read_csv(METRICS_PATH).iloc[0].to_dict()
    return metrics_dict

def load_feature_importance():
    """Read feature_importance.csv as a list of {'feature', 'importance'} dicts."""
    return pd.read_csv(FEATURE_IMPORTANCE_PATH).to_dict(orient="records")
