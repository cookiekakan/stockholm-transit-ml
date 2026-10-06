import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from src.storage.postgres import get_connection


def create_table():
    sql = """
    CREATE TABLE IF NOT EXISTS saved_predictions (
        prediction_id BIGSERIAL PRIMARY KEY,
        model_version TEXT,
        predicted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        trip_id TEXT NOT NULL,
        current_delay DOUBLE PRECISION NOT NULL,
        minutes_to_departure DOUBLE PRECISION NOT NULL,
        scheduled_hour INTEGER NOT NULL,
        weekday INTEGER NOT NULL,
        is_weekend INTEGER NOT NULL,
        travel_direction_code INTEGER NOT NULL,
        predicted_delay DOUBLE PRECISION NOT NULL,
        service_date DATE,
        code_version TEXT
        )
    """

    alter_sql = """
    ALTER TABLE saved_predictions
    ADD COLUMN IF NOT EXISTS code_version TEXT
    """

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql)
        cur.execute(alter_sql)
    print('Prediction table is ready')


def insert_prediction(trip_id, features, predicted_delay, model_version, code_version='unknown'):
    sql = """
    INSERT INTO saved_predictions (
        model_version,
        trip_id,
        current_delay,
        minutes_to_departure,
        scheduled_hour,
        weekday,
        is_weekend,
        travel_direction_code,
        predicted_delay,
        service_date,
        code_version
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    values = (
        model_version,
        trip_id,
        features["current_delay"],
        features["minutes_to_departure"],
        features["scheduled_hour"],
        features["weekday"],
        features["is_weekend"],
        features["travel_direction_code"],
        predicted_delay,
        features["service_date"],
        code_version
    )

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql, values)



if __name__ == "__main__":
    create_table()
