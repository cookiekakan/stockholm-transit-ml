"""
Monitor lack of data for a 24-hour window.

    uv run python src/pipelines/monitor_realtime_ingest.py

Checks for new observations in the last 24 hours.
If none are found, it exits with a non-zero status code, which can be used to trigger an alert.

"""
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from src.storage.postgres import get_connection

STOCKHOLM = ZoneInfo("Europe/Stockholm")

MONITOR_REALTIME_SQL = """
SELECT COUNT(*)
FROM realtime_observations
WHERE ingested_at >= NOW() - INTERVAL '24 hours';
"""

LAST_ROW_SQL = """
SELECT MAX(ingested_at)
FROM realtime_observations;
"""


def count_recent_rows(conn) -> int:
    """Amount of rows in realtime_observations in the last 24 hours."""
    with conn.cursor() as cur:
        cur.execute(MONITOR_REALTIME_SQL)
        return cur.fetchone()[0]


def last_ingested_at(conn) -> datetime:
    """The timestamp of the most recent row in realtime_observations."""
    with conn.cursor() as cur:
        cur.execute(LAST_ROW_SQL)
        return cur.fetchone()[0]


def is_problem(n_rows: int) -> bool:
    return n_rows < 1


def main() -> None:
    with get_connection() as conn:
        n_rows = count_recent_rows(conn)
        last_ts = last_ingested_at(conn)

    last_local = last_ts.astimezone(STOCKHOLM).strftime("%Y-%m-%d %H:%M")
    summary = (
        f"{n_rows} rows in realtime_observations in the last 24 hours. "
        f"Last row ingested at {last_local} (Stockholm time)."
    )

    if is_problem(n_rows):
        print(f"Warning: {summary}", file=sys.stderr)
        sys.exit(1)

    print(summary)


if __name__ == "__main__":
    main()