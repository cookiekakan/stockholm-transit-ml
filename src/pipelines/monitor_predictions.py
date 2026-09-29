"""
Score saved predictions against the final delay from KoDa.

    uv run python src/pipelines/monitor_predictions.py

Run it after the daily KoDa ingest. For every trip that now has a final
delay in historical_features, it compares the model's prediction with the
actual outcome and with a naive baseline ("the delay stays as it is now").
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Makes imports from src/... work when this file is executed directly.
sys.path.insert(0, str(PROJECT_ROOT))

from src.storage.postgres import get_connection

SCORE_SQL = """
WITH chosen_predictions AS (
    -- One prediction per trip: the latest one made before departure.
    SELECT DISTINCT ON (trip_id, service_date)
        prediction_id, predicted_at, trip_id, service_date,
        model_version, current_delay, predicted_delay
    FROM saved_predictions
    WHERE minutes_to_departure > 0 AND service_date IS NOT NULL
    ORDER BY trip_id, service_date, predicted_at DESC
),
actuals AS (
    -- historical_features has one snapshot row per trip and prediction_time
    -- (training examples, not model predictions). final_delay is the same
    -- on every snapshot, so collapse to one row per trip.
    SELECT trip_id, service_date, MAX(final_delay) AS final_delay
    FROM historical_features
    GROUP BY trip_id, service_date
)
SELECT
    p.prediction_id, p.predicted_at, p.trip_id, p.service_date,
    p.model_version, p.current_delay, p.predicted_delay,
    a.final_delay,
    p.predicted_delay - a.final_delay AS error,
    p.current_delay - a.final_delay AS naive_error
FROM chosen_predictions p
JOIN actuals a
  ON a.trip_id = p.trip_id
 AND a.service_date = p.service_date
ORDER BY p.service_date, p.trip_id
"""


def score(conn) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(SCORE_SQL)
        columns = [c.name for c in cur.description]
        return [dict(zip(columns, row, strict=True)) for row in cur.fetchall()]


def main() -> None:
    with get_connection() as conn:
        rows = score(conn)

    if not rows:
        print("no scored trips -- no saved prediction has a final delay yet")
        return

    print(f"{'service_date':12} {'trip_id':>20} {'model':>8} "
          f"{'predicted':>10} {'actual':>10} {'error':>8}")
    for r in rows:
        print(f"{r['service_date']!s:12} {r['trip_id']:>20} "
              f"{r['model_version']!s:>8} {r['predicted_delay']:>10.1f} "
              f"{r['final_delay']:>10.1f} {r['error']:>8.1f}")

    mae = sum(abs(r["error"]) for r in rows) / len(rows)
    naive_mae = sum(abs(r["naive_error"]) for r in rows) / len(rows)
    bias = sum(r["error"] for r in rows) / len(rows)
    worst = max(rows, key=lambda r: abs(r["error"]))

    print(f"\n{len(rows)} scored trips")
    print(f"model MAE  {mae:.1f} s   (bias {bias:+.1f} s)")
    print(f"naive MAE  {naive_mae:.1f} s   (current_delay as prediction)")
    print(f"worst trip {worst['trip_id']} on {worst['service_date']}  "
          f"off by {abs(worst['error']):.1f} s")


if __name__ == "__main__":
    main()
