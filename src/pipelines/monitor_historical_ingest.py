"""
Monitor ingested historical data after the GitHub Action "koda ingest (daily)".

    uv run python src/pipelines/monitor_historical_ingest.py

Looks at the service dates the daily ingest has just loaded and checks that
- the number of rows per service_date is reasonable (+-25 % from the recent
  daily average, or 100-300 rows if there is too little history)
  Days with 0 rows are already caught by GitHub Action koda ingest (daily) and are ignored here.
- current_delay is at most 3600 seconds (1 hour)
- minutes_to_departure is between 4.4 and 5.6, as prediction should be made
  ~5 minutes before departure.

If a check fails, a summary is printed to stderr and the script exits with a
non-zero status code, which makes the GitHub Actions run fail and triggers
the alert.
"""

import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from src.storage.postgres import get_connection

STOCKHOLM = ZoneInfo("Europe/Stockholm")

CHECK_DAYS = 2

# Expected rows per service_date.
MIN_ROWS = 100
MAX_ROWS = 300
ALLOWED_DEVIATION = 0.25
BASELINE_DAYS = 14
MIN_BASELINE_DAYS = 5

MAX_CURRENT_DELAY = 3600
MIN_MINUTES_TO_DEPARTURE = 4.4
MAX_MINUTES_TO_DEPARTURE = 5.6

MAX_ROWS_SHOWN = 10

ROWS_PER_DAY_SQL = """
SELECT service_date, COUNT(*)
FROM historical_features
WHERE service_date BETWEEN %(start)s AND %(end)s
GROUP BY service_date;
"""

CURRENT_DELAY_CONDITION = (
    "current_delay IS NULL OR current_delay > %(max_delay)s"
)
CURRENT_DELAY_ORDER = "current_delay DESC"

MINUTES_CONDITION = (
    "minutes_to_departure IS NULL "
    "OR minutes_to_departure NOT BETWEEN %(min_minutes)s AND %(max_minutes)s"
)

MINUTES_ORDER = "ABS(minutes_to_departure - 5) DESC"


def monitored_dates(today: date) -> list[date]:
    return [today - timedelta(days=n) for n in range(CHECK_DAYS, 0, -1)]


def fetch_daily_counts(
    conn,
    start: date,
    end: date,
) -> dict[date, int]:
    with conn.cursor() as cur:
        cur.execute(
            ROWS_PER_DAY_SQL,
            {"start": start, "end": end},
        )
        return dict(cur.fetchall())


def find_outliers(
    conn,
    condition: str,
    order_by: str,
    params: dict,
) -> tuple[int, list[dict]]:
    where = f"""
        service_date BETWEEN %(start)s AND %(end)s
        AND ({condition})
    """

    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT *
            FROM historical_features
            WHERE {where}
            ORDER BY {order_by}
            LIMIT {MAX_ROWS_SHOWN}
            """,
            params,
        )

        columns = [column.name for column in cur.description]
        rows = [
            dict(zip(columns, row, strict=True))
            for row in cur.fetchall()
        ]

    return len(rows), rows


def expected_range(
    baseline_counts: list[int],
) -> tuple[float, float]:
    if len(baseline_counts) >= MIN_BASELINE_DAYS:
        mean = sum(baseline_counts) / len(baseline_counts)
        return (
            mean * (1 - ALLOWED_DEVIATION),
            mean * (1 + ALLOWED_DEVIATION),
        )

    return MIN_ROWS, MAX_ROWS


def row_count_problems(
    counts: dict[date, int],
    check_dates: list[date],
    baseline_counts: list[int],
) -> list[str]:
    low, high = expected_range(baseline_counts)
    problems = []

    for d in check_dates:
        n = counts.get(d, 0)
        if n == 0:
            continue #0 inserts already caught by github action

        if n > high:
            problems.append(
                f"{d}: ingested nr of rows higher than expected ({n})"
            )
        elif n < low:
            problems.append(
                f"{d}: ingested nr of rows lower than expected ({n})"
            )

    return problems


def format_outliers(
    title: str,
    total: int,
    rows: list[dict],
) -> str:
    lines = [
        (
        f"{title}: {total} rows "
        f"(showing the {len(rows)} worst)"
        )
    ]

    for row in rows:
        lines.append(
            "  " + ", ".join(f"{k}={v}" for k, v in row.items())
        )

    return "\n".join(lines)


def main() -> None:
    check_dates = monitored_dates(
        datetime.now(STOCKHOLM).date()
    )
    start, end = check_dates[0], check_dates[-1]

    window = {
        "start": start,
        "end": end,
    }

    with get_connection() as conn:
        daily_counts = fetch_daily_counts(
            conn,
            start - timedelta(days=BASELINE_DAYS),
            end,
        )

        delay_total, delay_rows = find_outliers(
            conn,
            CURRENT_DELAY_CONDITION,
            CURRENT_DELAY_ORDER,
            {
                **window,
                "max_delay": MAX_CURRENT_DELAY,
            },
        )

        minutes_total, minutes_rows = find_outliers(
            conn,
            MINUTES_CONDITION,
            MINUTES_ORDER,
            {
                **window,
                "min_minutes": MIN_MINUTES_TO_DEPARTURE,
                "max_minutes": MAX_MINUTES_TO_DEPARTURE,
            },
        )

    baseline = [
        n
        for d, n in daily_counts.items()
        if d not in check_dates
    ]

    count_problems = row_count_problems(
        daily_counts,
        check_dates,
        baseline,
    )

    problems = []

    if count_problems:
        problems.append(
            "Row count outside expected range:\n  "
            + "\n  ".join(count_problems)
        )

    if delay_total:
        problems.append(
            format_outliers(
                f"current_delay above ({MAX_CURRENT_DELAY / 60:g}) mins",
                delay_total,
                delay_rows,
            )
        )

    if minutes_total:
        problems.append(
            format_outliers(
                "minutes_to_departure outside "
                f"{MIN_MINUTES_TO_DEPARTURE}-"
                f"{MAX_MINUTES_TO_DEPARTURE}",
                minutes_total,
                minutes_rows,
            )
        )

    rows_per_day = ", ".join(
        f"{d}: {daily_counts.get(d, 0)}"
        for d in check_dates
    )

    header = (
        f"Checked service_date {start} to {end}. "
        f"Rows per day: {rows_per_day}."
    )

    if problems:
        print(
            "\n\n".join([header, *problems]),
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"{header} All checks passed.")


if __name__ == "__main__":
    main()
