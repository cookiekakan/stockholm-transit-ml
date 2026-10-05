import os
from datetime import UTC, datetime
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


    CREATE TABLE IF NOT EXISTS live_features (
        feature_id BIGSERIAL PRIMARY KEY,

        service_date DATE NOT NULL,

        trip_id TEXT NOT NULL,
        stop_id TEXT NOT NULL,

        prediction_time TIMESTAMPTZ NOT NULL,
        ingested_at TIMESTAMPTZ NOT NULL,
        scheduled_departure TIMESTAMPTZ NOT NULL,

        current_delay DOUBLE PRECISION NOT NULL,
        minutes_to_departure DOUBLE PRECISION NOT NULL,

        travel_direction TEXT NOT NULL,
        travel_direction_code INTEGER NOT NULL,

        scheduled_hour INTEGER NOT NULL,
        weekday INTEGER NOT NULL,
        is_weekend INTEGER NOT NULL,

        canceled BOOLEAN NOT NULL DEFAULT FALSE,

        source TEXT NOT NULL DEFAULT 'trafiklab_realtime',
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

        UNIQUE (
            prediction_time,
            trip_id,
            stop_id
        )
    );

    CREATE INDEX IF NOT EXISTS idx_live_features_prediction_time
    ON live_features(prediction_time DESC);
    """

    realtime_observations_sql = """
    CREATE TABLE IF NOT EXISTS realtime_observations (
        observation_id BIGSERIAL PRIMARY KEY,

        trip_id TEXT NOT NULL,
        start_date DATE,
        stop_id TEXT NOT NULL,

        scheduled TIMESTAMPTZ NOT NULL,
        realtime TIMESTAMPTZ,
        delay DOUBLE PRECISION,

        direction TEXT,
        line TEXT,

        canceled BOOLEAN NOT NULL DEFAULT FALSE,
        is_realtime BOOLEAN,

        ingested_at TIMESTAMPTZ NOT NULL,
        source_timestamp TIMESTAMPTZ,
        source TEXT NOT NULL DEFAULT 'realtime',

        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

        UNIQUE (
            trip_id,
            stop_id,
            source_timestamp
        )
    );
    """

    trip_outcomes_sql = """
    CREATE TABLE IF NOT EXISTS trip_outcomes (
        outcome_id BIGSERIAL PRIMARY KEY,

        trip_id TEXT NOT NULL,
        start_date DATE NOT NULL,
        stop_id TEXT NOT NULL,

        scheduled_departure TIMESTAMPTZ NOT NULL,
        realtime_departure TIMESTAMPTZ,
        final_delay DOUBLE PRECISION,

        canceled BOOLEAN NOT NULL DEFAULT FALSE,
        is_realtime BOOLEAN,

        finalized_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        source TEXT NOT NULL DEFAULT 'trafiklab_trips',

        UNIQUE (
            trip_id,
            start_date,
            stop_id
        )
    );
    """

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql)
        cur.execute(realtime_observations_sql)
        cur.execute(trip_outcomes_sql)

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

    with get_connection() as conn, conn.cursor() as cur:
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

    with get_connection() as conn, conn.cursor() as cur:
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

    with get_connection() as conn, conn.cursor() as cur:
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


def insert_realtime_observations(df):
    if df.empty:
        raise ValueError(
            "Cannot insert an empty realtime observation dataset."
        )

    columns = [
        "trip_id",
        "start_date",
        "stop_id",
        "scheduled",
        "realtime",
        "delay",
        "direction",
        "line",
        "canceled",
        "is_realtime",
        "ingested_at",
        "source_timestamp",
        "source",
    ]

    insert_df = df[columns].copy()

    # Convert pandas NaN / NaT values to Python None
    # so PostgreSQL can store them as NULL.
    insert_df = (
        insert_df
        .astype(object)
        .where(
            pd.notna(insert_df),
            None,
        )
    )

    rows = list(
        insert_df.itertuples(
            index=False,
            name=None,
        )
    )

    sql = """
    INSERT INTO realtime_observations (
        trip_id,
        start_date,
        stop_id,
        scheduled,
        realtime,
        delay,
        direction,
        line,
        canceled,
        is_realtime,
        ingested_at,
        source_timestamp,
        source
    )
    VALUES (
        %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s,
        %s, %s, %s
    )
    ON CONFLICT (
        trip_id,
        stop_id,
        source_timestamp
    )
    DO UPDATE SET
        start_date = EXCLUDED.start_date,
        scheduled = EXCLUDED.scheduled,
        realtime = EXCLUDED.realtime,
        delay = EXCLUDED.delay,
        direction = EXCLUDED.direction,
        line = EXCLUDED.line,
        canceled = EXCLUDED.canceled,
        is_realtime = EXCLUDED.is_realtime,
        source_timestamp = EXCLUDED.source_timestamp,
        source = EXCLUDED.source
    RETURNING observation_id;
    """

    observation_ids = []

    with get_connection() as conn, conn.cursor() as cur:
        for row in rows:
            cur.execute(
                sql,
                row,
            )

            result = cur.fetchone()

            if result is None:
                raise RuntimeError(
                    "Database did not return observation_id."
                )

            observation_ids.append(
                result[0]
            )

    print(
        f"Stored {len(observation_ids)} "
        "realtime observation rows."
    )

    return observation_ids


def insert_trip_outcomes(df):
    if df.empty:
        raise ValueError(
            "Cannot insert an empty trip outcome dataset."
        )

    columns = [
        "trip_id",
        "start_date",
        "stop_id",
        "scheduled_departure",
        "realtime_departure",
        "final_delay",
        "canceled",
        "is_realtime",
        "source",
    ]

    insert_df = df[columns].copy()

    # Convert pandas NaN / NaT values to Python None
    # so PostgreSQL can store them as NULL.
    insert_df = (
        insert_df
        .astype(object)
        .where(
            pd.notna(insert_df),
            None,
        )
    )

    rows = list(
        insert_df.itertuples(
            index=False,
            name=None,
        )
    )

    sql = """
    INSERT INTO trip_outcomes (
        trip_id,
        start_date,
        stop_id,
        scheduled_departure,
        realtime_departure,
        final_delay,
        canceled,
        is_realtime,
        source
    )
    VALUES (
        %s, %s, %s, %s, %s,
        %s, %s, %s, %s
    )
    ON CONFLICT (
        trip_id,
        start_date,
        stop_id
    )
    DO UPDATE SET
        scheduled_departure = EXCLUDED.scheduled_departure,
        realtime_departure = EXCLUDED.realtime_departure,
        final_delay = EXCLUDED.final_delay,
        canceled = EXCLUDED.canceled,
        is_realtime = EXCLUDED.is_realtime,
        source = EXCLUDED.source,
        finalized_at = NOW()
    RETURNING outcome_id;
    """

    outcome_ids = []

    with get_connection() as conn, conn.cursor() as cur:
        for row in rows:
            cur.execute(
                sql,
                row,
            )

            result = cur.fetchone()

            if result is None:
                raise RuntimeError(
                    "Database did not return outcome_id."
                )

            outcome_ids.append(
                result[0]
            )

    print(
        f"Stored {len(outcome_ids)} "
        "trip outcome rows."
    )

    return outcome_ids


def get_pending_trip_outcomes(limit=50):
    query = """
    SELECT
        ro.trip_id,
        ro.start_date,
        ro.stop_id,
        MIN(ro.scheduled) AS scheduled_departure
    FROM realtime_observations ro
    LEFT JOIN trip_outcomes o
        ON o.trip_id = ro.trip_id
        AND o.start_date = ro.start_date
        AND o.stop_id = ro.stop_id
    LEFT JOIN trip_outcome_attempts a
        ON a.trip_id = ro.trip_id
        AND a.start_date = ro.start_date
        AND a.stop_id = ro.stop_id
    WHERE o.outcome_id IS NULL
        AND ro.start_date IS NOT NULL
        AND ro.scheduled <= NOW() - INTERVAL '5 minutes'
        -- The Trips API only keeps realtime data for the same day,
        -- so older departures can never be finalized.
        AND ro.scheduled >= NOW() - INTERVAL '6 hours'
        AND (a.attempts IS NULL OR a.attempts < 3)
    GROUP BY
        ro.trip_id,
        ro.start_date,
        ro.stop_id,
        a.attempts
    ORDER BY scheduled_departure
    LIMIT %s;
    """

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            query,
            (limit,),
        )
        rows = cur.fetchall()
        description = cur.description

    if description is None:
        raise RuntimeError(
            "Pending outcome query returned no column description."
        )

    columns = [
        desc[0]
        for desc in description
    ]

    df = pd.DataFrame(
        rows,
        columns=columns,
    )

    return df


def create_trip_outcome_attempts_table():
    sql = """
    CREATE TABLE IF NOT EXISTS trip_outcome_attempts(
        trip_id         TEXT NOT NULL,
        start_date      DATE NOT NULL,
        stop_id         TEXT NOT NULL,
        attempts        INTEGER NOT NULL DEFAULT 1,
        last_error      TEXT,
        last_attempt_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        PRIMARY KEY (trip_id, start_date, stop_id)
    )
    """
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql)


def record_failed_trip_outcome(trip_id, start_date, stop_id, error):
    sql = """
    INSERT INTO trip_outcome_attempts (trip_id, start_date, stop_id, last_error)
    VALUES (%s, %s, %s, %s)
    ON CONFLICT (trip_id, start_date, stop_id) DO UPDATE SET
        attempts        = trip_outcome_attempts.attempts + 1,
        last_error      = EXCLUDED.last_error,
        last_attempt_at = NOW()
    """
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql, (trip_id, start_date, stop_id, error))


def get_realtime_observations_for_live_features(
    target_minutes=5.0,
    tolerance_minutes=2.5,
    lookback_hours=0.5,
):
    lower_bound = target_minutes - tolerance_minutes
    upper_bound = target_minutes + tolerance_minutes

    query = """
    SELECT
        ro.trip_id,
        ro.stop_id,
        ro.scheduled,
        ro.realtime,
        ro.delay,
        ro.direction,
        ro.line,
        ro.canceled,
        ro.is_realtime,
        ro.ingested_at,
        ro.source_timestamp,
        ro.source
    FROM realtime_observations ro
    LEFT JOIN live_features lf
        ON lf.trip_id = ro.trip_id
        AND lf.stop_id = ro.stop_id
        AND lf.service_date = ro.start_date
    WHERE lf.feature_id IS NULL
        AND ro.start_date IS NOT NULL
        AND ro.source_timestamp IS NOT NULL
        AND ro.delay IS NOT NULL
        AND ro.direction IS NOT NULL
        AND ro.canceled = FALSE
        AND ro.source_timestamp >= NOW() - (%s * INTERVAL '1 hour')
        AND (
            EXTRACT(
                EPOCH FROM (
                    ro.scheduled
                    - ro.source_timestamp
                )
            ) / 60.0
        ) BETWEEN %s AND %s
    ORDER BY
        ro.trip_id,
        ro.source_timestamp;
    """

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            query,
            (   
                lookback_hours,
                lower_bound,
                upper_bound,
            ),
        )

        rows = cur.fetchall()
        description = cur.description

    if description is None:
        raise RuntimeError(
            "Realtime observation query returned "
            "no column description."
        )

    columns = [
        desc[0]
        for desc in description
    ]

    return pd.DataFrame(
        rows,
        columns=columns,
    )


def insert_live_features(df):
    if df.empty:
        raise ValueError(
            "Cannot insert an empty live feature dataset."
        )

    columns = [
        "service_date",
        "trip_id",
        "stop_id",
        "prediction_time",
        "ingested_at",
        "scheduled_departure",
        "current_delay",
        "minutes_to_departure",
        "travel_direction",
        "travel_direction_code",
        "scheduled_hour",
        "weekday",
        "is_weekend",
        "canceled",
        "source",
    ]

    rows = list(
        df[columns].itertuples(
            index=False,
            name=None,
        )
    )

    sql = """
    INSERT INTO live_features (
        service_date,
        trip_id,
        stop_id,
        prediction_time,
        ingested_at,
        scheduled_departure,
        current_delay,
        minutes_to_departure,
        travel_direction,
        travel_direction_code,
        scheduled_hour,
        weekday,
        is_weekend,
        canceled,
        source
    )
    VALUES (
        %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s,
        %s, %s, %s, %s, %s
    )
    ON CONFLICT (
        prediction_time,
        trip_id,
        stop_id
    )
    DO UPDATE SET
        ingested_at = EXCLUDED.ingested_at,
        scheduled_departure = EXCLUDED.scheduled_departure,
        current_delay = EXCLUDED.current_delay,
        minutes_to_departure = EXCLUDED.minutes_to_departure,
        travel_direction = EXCLUDED.travel_direction,
        travel_direction_code = EXCLUDED.travel_direction_code,
        scheduled_hour = EXCLUDED.scheduled_hour,
        weekday = EXCLUDED.weekday,
        is_weekend = EXCLUDED.is_weekend,
        canceled = EXCLUDED.canceled,
        source = EXCLUDED.source
    RETURNING feature_id;
    """

    feature_ids = []

    with get_connection() as conn, conn.cursor() as cur:
        for row in rows:
            cur.execute(
                sql,
                row,
            )

            result = cur.fetchone()

            if result is None:
                raise RuntimeError(
                    "Database did not return feature_id."
                )

            feature_ids.append(
                result[0]
            )

    print(
        f"Stored {len(feature_ids)} live feature rows."
    )

    return feature_ids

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

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            sql,
            (service_date,),
        )

        result = cur.fetchone()

    if result is None:
        return False

    return bool(result[0])


# The _ensure_utc() function below normalizes the label to UTC for consistency with other scripts that hardcode an assumption of UTC.
def _ensure_utc(df, datetime_columns):

    df = df.copy()
    for col in datetime_columns:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True)
    return df


# This function is used in the model training script to load the training data from the database.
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

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(query)
        rows = cur.fetchall()
        description = cur.description

    if description is None:
        raise RuntimeError("Query returned no column description.")
    columns = [desc[0] for desc in description]

    df = pd.DataFrame(rows, columns=columns)
    df = _ensure_utc(df, ["prediction_time"])
    return df


# This function is not used in the model training script, but it is provided for completeness and potential future use.
def get_historical_features():
    """Read ALL rows from historical_features as a pandas DataFrame.

    Raises RuntimeError if DATABASE_URL is missing (via get_connection()).
    """
    query = "SELECT * FROM historical_features;"

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(query)
        rows = cur.fetchall()
        description = cur.description
        if description is None:
            raise RuntimeError("Query returned no column description.")
        columns = [desc[0] for desc in description]

    df = pd.DataFrame(rows, columns=columns)
    df = _ensure_utc(df, ["prediction_time", "scheduled_departure", "target_time", "created_at"])

    return df


def get_latest_live_features(travel_direction_code):
    query = """
    SELECT service_date, trip_id, scheduled_departure, prediction_time, current_delay, minutes_to_departure, travel_direction_code, scheduled_hour, weekday, is_weekend
    FROM live_features 
    WHERE travel_direction_code = %s AND canceled = FALSE
    ORDER BY prediction_time DESC
    LIMIT 1;
    """

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(query, (travel_direction_code,))
        row = cur.fetchone()
        description = cur.description
        if description is None:
            raise RuntimeError("Query returned no column description.")
        columns = [desc[0] for desc in description]

    # No live data for this direction yet -> let the caller decide what to do
    if row is None:
        return None

    live_features = dict(zip(columns, row))
    
    return live_features


def finalize_pending_trip_outcomes(limit=50):
    sql = """
    INSERT INTO trip_outcomes (
        trip_id,
        start_date,
        stop_id,
        scheduled_departure,
        realtime_departure,
        final_delay,
        canceled,
        is_realtime,
        source
    )
    SELECT DISTINCT ON (ro.trip_id, ro.start_date, ro.stop_id)
        ro.trip_id,
        ro.start_date,
        ro.stop_id,
        ro.scheduled AS scheduled_departure,
        ro.realtime AS realtime_departure,
        ro.delay AS final_delay,
        ro.canceled,
        ro.is_realtime,
        'realtime_observations' AS source
    FROM realtime_observations ro
    LEFT JOIN trip_outcomes o
        ON o.trip_id = ro.trip_id
        AND o.start_date = ro.start_date
        AND o.stop_id = ro.stop_id
    WHERE o.outcome_id IS NULL
        AND ro.start_date IS NOT NULL
        AND ro.scheduled <= NOW() - INTERVAL '5 minutes'
        AND ro.scheduled >= NOW() - INTERVAL '6 hours'
    ORDER BY ro.trip_id, ro.start_date, ro.stop_id, ro.source_timestamp DESC
    LIMIT %s
    RETURNING outcome_id;
    """
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql, (limit,))
        rows = cur.fetchall()
        conn.commit()
    return len(rows)


def get_monitoring_daily_metrics(limit=30):
    if limit < 1:
        raise ValueError(
            "Monitoring metrics limit must be at least 1."
        )

    sql = """
    SELECT
        service_date,
        scored_trips,
        model_mae,
        naive_mae,
        bias,
        status,
        calculated_at
    FROM monitoring_daily_metrics
    ORDER BY service_date DESC
    LIMIT %s;
    """

    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                sql,
                (limit,),
            )

            rows = cur.fetchall()

            columns = [
                column.name
                for column in cur.description
            ]

    except psycopg.errors.UndefinedTable:
        return []

    return [
        dict(
            zip(
                columns,
                row,
                strict=True,
            )
        )
        for row in rows
    ]


def get_realtime_ingest_status():
    sql = """
    SELECT
        COUNT(*) AS rows_last_24h,
        MAX(ingested_at) AS last_ingested_at
    FROM realtime_observations
    WHERE ingested_at >= NOW() - INTERVAL '24 hours';
    """

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql)
        row = cur.fetchone()

    rows_last_24h, last_ingested_at = row

    status = (
        "OK"
        if rows_last_24h > 0
        else "NO_DATA"
    )

    return {
        "status": status,
        "rows_last_24h": rows_last_24h,
        "last_ingested_at": last_ingested_at,
    }



def create_pipeline_runs_table():
    sql = """
    CREATE TABLE IF NOT EXISTS pipeline_runs (
        run_id BIGSERIAL PRIMARY KEY,
        pipeline_name TEXT NOT NULL,
        started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        finished_at TIMESTAMPTZ,
        status TEXT NOT NULL,
        runtime_seconds DOUBLE PRECISION,
        observations_stored INTEGER,
        live_features_stored INTEGER,
        outcomes_finalized INTEGER,
        outcomes_skipped INTEGER,
        outcomes_failed INTEGER,
        error_message TEXT,
        git_commit TEXT,
        container_image TEXT
    );

    ALTER TABLE pipeline_runs
        ADD COLUMN IF NOT EXISTS git_commit TEXT;

    ALTER TABLE pipeline_runs
        ADD COLUMN IF NOT EXISTS container_image TEXT;
    """

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql)


def start_pipeline_run(
    pipeline_name: str,
    *,
    git_commit: str,
    container_image: str,
) -> int:
    sql = """
    INSERT INTO pipeline_runs (
        pipeline_name,
        status,
        git_commit,
        container_image
    )
    VALUES (
        %s,
        'RUNNING',
        %s,
        %s
    )
    RETURNING run_id;
    """

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            sql,
            (
                pipeline_name,
                git_commit,
                container_image,
            ),
        )

        row = cur.fetchone()

    if row is None:
        raise RuntimeError(
            "Database did not return pipeline run ID."
        )

    return row[0]


def finish_pipeline_run(
    run_id: int,
    *,
    status: str,
    runtime_seconds: float,
    observations_stored: int,
    live_features_stored: int,
    outcomes_finalized: int,
    outcomes_skipped: int,
    outcomes_failed: int,
    error_message: str | None = None,
):
    sql = """
    UPDATE pipeline_runs
    SET
        finished_at = NOW(),
        status = %s,
        runtime_seconds = %s,
        observations_stored = %s,
        live_features_stored = %s,
        outcomes_finalized = %s,
        outcomes_skipped = %s,
        outcomes_failed = %s,
        error_message = %s
    WHERE run_id = %s;
    """

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            sql,
            (
                status,
                runtime_seconds,
                observations_stored,
                live_features_stored,
                outcomes_finalized,
                outcomes_skipped,
                outcomes_failed,
                error_message,
                run_id,
            ),
        )


def get_latest_pipeline_run(
    pipeline_name="realtime_pipeline",
):
    sql = """
    SELECT
        run_id,
        pipeline_name,
        started_at,
        finished_at,
        status,
        runtime_seconds,
        observations_stored,
        live_features_stored,
        outcomes_finalized,
        outcomes_skipped,
        outcomes_failed,
        git_commit,
        container_image
    FROM pipeline_runs
    WHERE pipeline_name = %s
    ORDER BY started_at DESC
    LIMIT 1;
    """


    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                sql,
                (pipeline_name,),
            )

            row = cur.fetchone()

            if row is None:
                return None

            columns = [
                column.name
                for column in cur.description
            ]

    except psycopg.errors.UndefinedTable:
        return None

    result = dict(
        zip(
            columns,
            row,
            strict=True,
        )
    )

    last_run_at = (
        result["finished_at"]
        or result["started_at"]
    )

    health_status, age_seconds = (
        calculate_pipeline_health(
            result["status"],
            last_run_at,
        )
    )

    result["health_status"] = health_status
    result["age_seconds"] = age_seconds

    return result

def calculate_pipeline_health(
    status: str,
    last_run_at: datetime,
    *,
    now: datetime | None = None,
) -> tuple[str, float]:
    if now is None:
        now = datetime.now(UTC)

    age_seconds = (
        now - last_run_at
    ).total_seconds()

    if status == "FAILED":
        health_status = "FAILED"
    elif status == "PARTIAL":
        health_status = "WARNING"
    elif age_seconds > 15 * 60:
        health_status = "STALE"
    elif status == "RUNNING":
        health_status = "RUNNING"
    else:
        health_status = "HEALTHY"

    return health_status, age_seconds

def get_koda_pipeline_status():
    sql = """
    WITH latest_day AS (
        SELECT
            service_date,
            features_loaded,
            feature_rows
        FROM koda_ingestion_days
        ORDER BY service_date DESC
        LIMIT 1
    ),
    hour_summary AS (
        SELECT
            h.service_date,
            COUNT(*) AS hours_total,
            COUNT(*) FILTER (
                WHERE h.status = 'complete'
            ) AS hours_complete,
            COUNT(*) FILTER (
                WHERE h.status = 'empty'
            ) AS hours_empty,
            COUNT(*) FILTER (
                WHERE h.status = 'unavailable'
            ) AS hours_unavailable,
            COUNT(*) FILTER (
                WHERE h.status = 'failed'
            ) AS hours_failed,
            MAX(h.updated_at) AS last_updated_at
        FROM koda_hour_status h
        JOIN latest_day d
            ON d.service_date = h.service_date
        GROUP BY h.service_date
    )
    SELECT
        d.service_date,
        (
            (
                NOW()
                AT TIME ZONE 'Europe/Stockholm'
            )::date - 1
        ) AS expected_service_date,
        d.features_loaded,
        d.feature_rows,
        COALESCE(h.hours_total, 0) AS hours_total,
        COALESCE(h.hours_complete, 0) AS hours_complete,
        COALESCE(h.hours_empty, 0) AS hours_empty,
        COALESCE(h.hours_unavailable, 0) AS hours_unavailable,
        COALESCE(h.hours_failed, 0) AS hours_failed,
        h.last_updated_at
    FROM latest_day d
    LEFT JOIN hour_summary h
        ON h.service_date = d.service_date;
    """

    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql)
        row = cur.fetchone()

        if row is None:
            return {
                "status": "NO_DATA",
                "service_date": None,
            }

        columns = [
            column.name
            for column in cur.description
        ]

    result = dict(
        zip(
            columns,
            row,
            strict=True,
        )
    )

    if (
        result["service_date"]
        < result["expected_service_date"]
    ):
        status = "STALE"

    elif not result["features_loaded"]:
        status = "INCOMPLETE"

    elif result["hours_failed"] > 0:
        status = "WARNING"

    else:
        status = "OK"

    result["status"] = status

    return result


if __name__ == "__main__":
    create_tables()