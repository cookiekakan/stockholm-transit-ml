"""
Score saved predictions against the final delay from trip_outcomes.

    uv run python src/pipelines/monitor_predictions.py

Can be run at any time. For every trip that now has a final delay in
trip_outcomes, it compares the model's prediction with the
actual outcome and with a naive baseline ("the delay stays as it is now"),
and upserts the result into monitor_predictions (one row per trip).
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Makes imports from src/... work when this file is executed directly.
sys.path.insert(0, str(PROJECT_ROOT))

from src.storage.postgres import get_connection

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS monitor_predictions (
    trip_id         TEXT NOT NULL,
    service_date    DATE NOT NULL,
    prediction_id   BIGINT NOT NULL,
    predicted_at    TIMESTAMPTZ NOT NULL,
    model_version   TEXT NOT NULL,
    current_delay   DOUBLE PRECISION NOT NULL,
    predicted_delay DOUBLE PRECISION NOT NULL,
    final_delay     DOUBLE PRECISION NOT NULL,
    error           DOUBLE PRECISION GENERATED ALWAYS AS (predicted_delay - final_delay) STORED,
    naive_error     DOUBLE PRECISION GENERATED ALWAYS AS (current_delay - final_delay) STORED,
    scored_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (trip_id, service_date)
)
"""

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
    -- trip_outcomes has one row per departure. The row is written about
    -- 10 min after the train has left (finalized_at).
    -- NOTE: start_date is the date the trip starts, not strictly our
    -- service_date, so predictions for trips departing just after
    -- midnight (local time) will not find a match.
    SELECT trip_id, start_date AS service_date, final_delay
    FROM trip_outcomes
    WHERE canceled = false AND is_realtime = true AND final_delay IS NOT NULL
)
SELECT
    p.prediction_id, p.predicted_at, p.trip_id, p.service_date,
    COALESCE(p.model_version, 'unknown') AS model_version, p.current_delay, p.predicted_delay,
    a.final_delay,
    p.predicted_delay - a.final_delay AS error,
    p.current_delay - a.final_delay AS naive_error
FROM chosen_predictions p
JOIN actuals a
  ON a.trip_id = p.trip_id
 AND a.service_date = p.service_date
ORDER BY p.service_date, p.trip_id
"""


CREATE_DAILY_METRICS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS monitoring_daily_metrics (
    service_date    DATE PRIMARY KEY,
    scored_trips    INTEGER NOT NULL,
    model_mae       DOUBLE PRECISION NOT NULL,
    naive_mae       DOUBLE PRECISION NOT NULL,
    bias            DOUBLE PRECISION NOT NULL,
    status          TEXT NOT NULL,
    calculated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
)
"""


def score(conn) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(SCORE_SQL)
        columns = [c.name for c in cur.description]
        return [dict(zip(columns, row, strict=True)) for row in cur.fetchall()]


def create_table(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(CREATE_TABLE_SQL)


def create_daily_metrics_table(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(CREATE_DAILY_METRICS_TABLE_SQL)


STORE_SQL = """
    INSERT INTO monitor_predictions (
        trip_id, service_date, prediction_id, predicted_at,
        model_version, current_delay, predicted_delay, final_delay
    ) VALUES (
        %(trip_id)s, %(service_date)s, %(prediction_id)s, %(predicted_at)s,
        %(model_version)s, %(current_delay)s, %(predicted_delay)s, %(final_delay)s
    )
    ON CONFLICT (trip_id, service_date) DO UPDATE SET
        prediction_id   = EXCLUDED.prediction_id,
        predicted_at    = EXCLUDED.predicted_at,
        model_version   = EXCLUDED.model_version,
        current_delay   = EXCLUDED.current_delay,
        predicted_delay = EXCLUDED.predicted_delay,
        final_delay     = EXCLUDED.final_delay,
        scored_at       = NOW()
"""


def store(conn, rows: list[dict]) -> int:
    """Write the scored trips to monitor_predictions, one row per trip.

    error and naive_error are not inserted because they are generated
    columns. Each row dict has more keys than the query uses; psycopg
    only reads the named placeholders.
    """
    if not rows:
        return 0

    with conn.cursor() as cur:
        cur.executemany(STORE_SQL, rows)
    return len(rows)


STORE_DAILY_METRIC_SQL = """
INSERT INTO monitoring_daily_metrics (
    service_date,
    scored_trips,
    model_mae,
    naive_mae,
    bias,
    status
)
VALUES (
    %(service_date)s,
    %(n)s,
    %(model_mae)s,
    %(naive_mae)s,
    %(bias)s,
    %(status)s
)
ON CONFLICT (service_date)
DO UPDATE SET
    scored_trips = EXCLUDED.scored_trips,
    model_mae = EXCLUDED.model_mae,
    naive_mae = EXCLUDED.naive_mae,
    bias = EXCLUDED.bias,
    status = EXCLUDED.status,
    calculated_at = NOW()
"""


def store_daily_metrics(
    conn,
    metrics: list[dict],
) -> int:
    if not metrics:
        return 0

    with conn.cursor() as cur:
        cur.executemany(
            STORE_DAILY_METRIC_SQL,
            metrics,
        )

    return len(metrics)


def calculate_metrics(rows: list[dict]) -> dict:
    if not rows:
        return {
            "n": 0,
            "model_mae": None,
            "naive_mae": None,
            "bias": None,
            "status": "NO_DATA",
        }

    n = len(rows)

    model_mae = (
        sum(abs(r["error"]) for r in rows)
        / n
    )

    naive_mae = (
        sum(abs(r["naive_error"]) for r in rows)
        / n
    )

    bias = (
        sum(r["error"] for r in rows)
        / n
    )

    if n < 5:
        status = "INSUFFICIENT_DATA"
    elif model_mae > naive_mae:
        status = "DEGRADED"
    else:
        status = "OK"

    return {
        "n": n,
        "model_mae": model_mae,
        "naive_mae": naive_mae,
        "bias": bias,
        "status": status,
    }


def calculate_daily_metrics(rows: list[dict]) -> list[dict]:
    grouped = {}

    for row in rows:
        service_date = row["service_date"]

        grouped.setdefault(
            service_date,
            [],
        ).append(row)

    daily_metrics = []

    for service_date, day_rows in sorted(grouped.items()):
        metrics = calculate_metrics(day_rows)

        daily_metrics.append(
            {
                "service_date": service_date,
                **metrics,
            }
        )

    return daily_metrics


def main() -> None:
    with get_connection() as conn:
        create_table(conn)
        create_daily_metrics_table(conn)

        rows = score(conn)

        _n_stored = store(
            conn,
            rows,
        )

        daily_metrics = calculate_daily_metrics(
            rows
        )

        _n_daily = store_daily_metrics(
            conn,
            daily_metrics,
        )

    if not rows:
        print(
            "No scored trips -- no saved prediction "
            "has a final delay yet."
        )
        return

    latest_metrics = daily_metrics[-1]

    print(
        f"{'service_date':12} "
        f"{'trip_id':>20} "
        f"{'model':>8} "
        f"{'predicted':>10} "
        f"{'actual':>10} "
        f"{'error':>8}"
    )

    for r in rows:
        print(
            f"{r['service_date']!s:12} "
            f"{r['trip_id']:>20} "
            f"{str(r['model_version'])[:8]:>8} "
            f"{r['predicted_delay']:>10.1f} "
            f"{r['final_delay']:>10.1f} "
            f"{r['error']:>8.1f}"
        )

    print()
    print(
    f"Scored trips for latest service date: "
    f"{latest_metrics['n']}"
)
    print(
        f"Model MAE:   "
        f"{latest_metrics['model_mae']:.2f} s"
    )
    print(
        f"Naive MAE:   "
        f"{latest_metrics['naive_mae']:.2f} s"
    )
    print(
        f"Bias:        "
        f"{latest_metrics['bias']:+.2f} s"
    )
    print(
        f"Status:      "
        f"{latest_metrics['status']}"
    )

    if latest_metrics["status"] == "DEGRADED":
        print(
            "Model degradation detected: "
            "model MAE is worse than naive baseline.",
            file=sys.stderr,
        )
        sys.exit(1)

if __name__ == "__main__":
    main()
