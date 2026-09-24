import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from models.upload_to_hub import is_new_model_better

# Skapa en testfunktion för funktionen:

# def is_new_model_better(new_metrics, previous_metrics):
#     if previous_metrics is None:
#         return True
#     new_mae = new_metrics['test_mae']
#     previous_mae = previous_metrics['test_mae']
#     return new_mae < previous_mae

# Fyra möjliga scenarier: previous_metrics = None -> True
# new_mae < previous_mae -> True
# new_mae > previous_mae -> False
# new_mae = previous_mae -> False


def test_no_previous_model_returns_true():
    new_metrics = {"test_mae": 15.0}

    result = is_new_model_better(new_metrics=new_metrics, previous_metrics=None)

    assert result is True


def test_new_model_is_better_returns_true():
    new_metrics = {"test_mae": 15.0}
    previous_metrics = {"test_mae": 17.0}

    result = is_new_model_better(new_metrics=new_metrics, previous_metrics=previous_metrics)

    assert result is True


def test_previous_model_equal_returns_false():
    new_metrics = {"test_mae": 15.0}
    previous_metrics = {"test_mae": 15.0}

    result = is_new_model_better(new_metrics=new_metrics, previous_metrics=previous_metrics)

    assert result is False


def test_previous_model_is_better_returns_false():
    new_metrics = {"test_mae": 15.0}
    previous_metrics = {"test_mae": 13.0}

    result = is_new_model_better(new_metrics=new_metrics, previous_metrics=previous_metrics)

    assert result is False
