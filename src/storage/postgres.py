import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")


def get_connection():
    database_url = os.environ.get("DATABASE_URL")

    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured."
        )

    return psycopg.connect(database_url)


def ensure_historical_features_table():
    """
    Create the historical KoDa feature table if it does not exist.
    """

    sql = """
    CREATE TABLE IF NOT EXISTS historical_features (
        feature_id BIGSERIAL PRIMARY KEY,

        service_date DATE NOT NULL,
        trip_id TEXT NOT NULL,
        stop_id TEXT NOT NULL,

        prediction_time TIMESTAMPTZ NOT NULL,
        scheduled_departure TIMESTAMPTZ NOT NULL,

        current_delay DOUBLE PRECISION NOT NULL,
        minutes_to_departure DOUBLE PRECISION NOT NULL,

        travel_direction TEXT NOT NULL,
        travel_direction_code INTEGER NOT NULL,

        scheduled_hour INTEGER NOT NULL,
        weekday INTEGER NOT NULL,
        is_weekend INTEGER NOT NULL,

        final_delay DOUBLE PRECISION NOT NULL,
        target_time TIMESTAMPTZ,
        target_minutes_after_departure DOUBLE PRECISION,

        source TEXT NOT NULL DEFAULT 'koda',
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

        UNIQUE (
            service_date,
            trip_id,
            stop_id,
            prediction_time
        )
    );
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)

    print("historical_features table is ready.")


def insert_historical_features(df):
    """
    Insert historical KoDa feature rows into PostgreSQL.

    Existing rows with the same unique key are skipped.
    """

    sql = """
    INSERT INTO historical_features (
        service_date,
        trip_id,
        stop_id,
        prediction_time,
        scheduled_departure,
        current_delay,
        minutes_to_departure,
        travel_direction,
        travel_direction_code,
        scheduled_hour,
        weekday,
        is_weekend,
        final_delay,
        target_time,
        target_minutes_after_departure
    )
    VALUES (
        %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s
    )
    ON CONFLICT (
        service_date,
        trip_id,
        stop_id,
        prediction_time
    )
    DO NOTHING;
    """

    rows = list(
        df[
            [
                "service_date",
                "trip_id",
                "stop_id",
                "prediction_time",
                "scheduled_departure",
                "current_delay",
                "minutes_to_departure",
                "travel_direction",
                "travel_direction_code",
                "scheduled_hour",
                "weekday",
                "is_weekend",
                "final_delay",
                "target_time",
                "target_minutes_after_departure",
            ]
        ].itertuples(
            index=False,
            name=None,
        )
    )

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                sql,
                rows,
            )

    print(
        f"Processed {len(rows)} historical feature rows."
    )


if __name__ == "__main__":
    ensure_historical_features_table()