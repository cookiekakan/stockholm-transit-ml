import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.pipelines.monitor_realtime_ingest import is_problem

# 0 rader -> True (inget har kommit in, larma)
# normalt antal rader -> False


def test_zero_rows_is_a_problem():
    result = is_problem(0)

    assert result is True


def test_normal_number_of_rows_is_not_a_problem():
    result = is_problem(500)

    assert result is False