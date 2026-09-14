import os
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")


def get_connection():
    database_url = os.environ.get("DATABASE_URL")

    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is missing."
        )

    return psycopg.connect(database_url)


def create_tables():
    sql = """
    CREATE TABLE IF NOT EXISTS koda_ingestion_days (
        service_date DATE PRIMARY KEY,
        features_loaded BOOLEAN NOT NULL DEFAULT FALSE,
        feature_rows INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );


    CREATE TABLE IF NOT EXISTS koda_hour_status (
        service_date DATE NOT NULL,
        hour SMALLINT NOT NULL,
        status TEXT NOT NULL,
        silver_rows INTEGER NOT NULL DEFAULT 0,
        error_message TEXT,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

        PRIMARY KEY (
            service_date,
            hour
        ),

        FOREIGN KEY (
            service_date
        )
        REFERENCES koda_ingestion_days(service_date)
        ON DELETE CASCADE,

        CHECK (
            hour BETWEEN 0 AND 23
        ),

        CHECK (
            status IN (
                'complete',
                'empty',
                'unavailable',
                'failed'
            )
        )
    );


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

        FOREIGN KEY (
            service_date
        )
        REFERENCES koda_ingestion_days(service_date)
        ON DELETE CASCADE,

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

    print("Database tables are ready.")


def create_ingestion_day(service_date):
    sql = """
    INSERT INTO koda_ingestion_days (
        service_date
    )
    VALUES (%s)

    ON CONFLICT (service_date)
    DO UPDATE SET
        features_loaded = FALSE,
        feature_rows = 0;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql,
                (service_date,),
            )


def upsert_koda_hour_status(
    service_date,
    hour,
    status,
    silver_rows=0,
    error_message=None,
):
    sql = """
    INSERT INTO koda_hour_status (
        service_date,
        hour,
        status,
        silver_rows,
        error_message
    )
    VALUES (%s, %s, %s, %s, %s)

    ON CONFLICT (
        service_date,
        hour
    )
    DO UPDATE SET
        status = EXCLUDED.status,
        silver_rows = EXCLUDED.silver_rows,
        error_message = EXCLUDED.error_message,
        updated_at = NOW();
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql,
                (
                    service_date,
                    hour,
                    status,
                    silver_rows,
                    error_message,
                ),
            )

def replace_historical_features(df):
    if df.empty:
        raise ValueError(
            "Cannot replace historical features with an empty dataset."
        )

    service_dates = (
        df["service_date"]
        .astype(str)
        .unique()
    )

    if len(service_dates) != 1:
        raise ValueError(
            "Expected exactly one service_date "
            "when replacing daily features."
        )

    service_date = service_dates[0]

    columns = [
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

    rows = list(
        df[columns].itertuples(
            index=False,
            name=None,
        )
    )

    insert_sql = """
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
    );
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM historical_features
                WHERE service_date = %s;
                """,
                (service_date,),
            )

            cur.executemany(
                insert_sql,
                rows,
            )

            cur.execute(
                """
                UPDATE koda_ingestion_days
                SET
                    features_loaded = TRUE,
                    feature_rows = %s
                WHERE service_date = %s;
                """,
                (
                    len(rows),
                    service_date,
                ),
            )

    print(
        f"Replaced historical features for "
        f"{service_date}: {len(rows)} rows."
    )

def is_koda_day_finalized(service_date):
    sql = """
    SELECT EXISTS (
            SELECT 1
            FROM koda_ingestion_days AS day
            WHERE day.service_date = %s
            AND day.features_loaded = TRUE
            AND (
                SELECT COUNT(*)
                FROM koda_hour_status AS hour_status
                WHERE hour_status.service_date = day.service_date
                    AND hour_status.status IN (
                        'complete',
                        'empty',
                        'unavailable'
                    )
            ) = 24
        );
        """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                sql,
                (service_date,),
            )

            result = cur.fetchone()

    if result is None:
        return False

    return bool(result[0])

# Note: cursor-based get_historical_features() returns tz-aware timestamps labeled
# GMT instead of UTC (functionally identical, no offset difference) — cosmetic
# difference from the previous pd.read_sql implementation.

def _ensure_utc(df, datetime_columns):
    """Force tz-aware datetime columns to be explicitly labeled UTC.

    psycopg's cursor-based reads return timezone-aware timestamps that
    are functionally UTC (zero offset) but may be labeled GMT instead
    of UTC. Several other scripts in the pipeline hardcode an
    assumption of UTC, so we normalize the label here rather than in
    every caller.
    """
    df = df.copy()
    for col in datetime_columns:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True)
    return df

def get_historical_features():
    """Read all rows from historical_features as a pandas DataFrame.

    Raises RuntimeError if DATABASE_URL is missing (via get_connection()).
    """
    query = "SELECT * FROM historical_features;"

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            rows = cur.fetchall()
            description = cur.description
            if description is None:
                raise RuntimeError("Query returned no column description.")
            columns = [desc[0] for desc in description]

    df = pd.DataFrame(rows, columns=columns)
    df = _ensure_utc(df, ["prediction_time", "scheduled_departure", "target_time", "created_at"])

    return df


def load_training_data():
    query = """
        SELECT
            service_date,
            prediction_time,
            current_delay,
            minutes_to_departure,
            scheduled_hour,
            weekday,
            is_weekend,
            travel_direction_code,
            final_delay
        FROM historical_features
        ORDER BY service_date, prediction_time;
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            rows = cur.fetchall()
            description = cur.description

    if description is None:
        raise RuntimeError("Query returned no column description.")
    columns = [desc[0] for desc in description]

    df = pd.DataFrame(rows, columns=columns)
    df = _ensure_utc(df, ["prediction_time"])
    return df


if __name__ == "__main__":
    create_tables()