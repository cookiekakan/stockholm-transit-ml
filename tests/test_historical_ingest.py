import sys
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.pipelines.monitor_historical_ingest import (
    expected_range,
    monitored_dates,
    row_count_problems,
)

D1 = date(2026, 9, 29)
D2 = date(2026, 9, 30)


def test_window_is_the_two_days_the_ingest_loads():
    assert monitored_dates(date(2026, 10, 1)) == [D1, D2]


def test_range_is_25_percent_around_the_average():
    assert expected_range([200] * 7) == (150.0, 250.0)


def test_normal_row_counts_are_not_a_problem():
    problems = row_count_problems({D1: 200, D2: 210}, [D1, D2], [200] * 7)

    assert problems == []


def test_day_without_rows_is_ignored():
    # 0 rows is caught by the separate koda ingest check
    problems = row_count_problems({D1: 200}, [D1, D2], [200] * 7)
    assert problems == []


def test_day_with_too_few_rows_is_a_problem():
    problems = row_count_problems({D1: 10}, [D1], [200] * 7)
    assert len(problems) == 1