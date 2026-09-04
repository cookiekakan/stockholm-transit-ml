import argparse
from datetime import datetime
from pathlib import Path
import os

import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv


load_dotenv()


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_DIR = PROJECT_ROOT / "data/gold/training/datasets"

TABLE_NAME = "ragsved_line19_training"

KEY_COLUMNS = ["service_date", "trip_id", "stop_id"]


def valid_date(value):
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError(
            "Date must use YYYY-MM-DD format"
        )
    return value


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-date", required=True, type=valid_date)
    parser.add_argument("--end-date", required=True, type=valid_date)
    return parser.parse_args()


def load_dataset(start_date, end_date):
    file = (
        DATASET_DIR
        / f"ragsved_line19_training_{start_date}_to_{end_date}.parquet"
    )

    if not file.exists():
        raise FileNotFoundError(f"Missing dataset file: {file}")

    return pd.read_parquet(file)


def upload_to_neon(df, engine):
    columns = list(df.columns)
    update_columns = [c for c in columns if c not in KEY_COLUMNS]

    insert_cols = ", ".join(columns)
    value_placeholders = ", ".join(f":{c}" for c in columns)
    conflict_cols = ", ".join(KEY_COLUMNS)
    update_clause = ", ".join(
        f"{c} = EXCLUDED.{c}" for c in update_columns
    )

    upsert_sql = text(
        f"""
        INSERT INTO {TABLE_NAME} ({insert_cols})
        VALUES ({value_placeholders})
        ON CONFLICT ({conflict_cols})
        DO UPDATE SET {update_clause}
        """
    )

    records = df.to_dict(orient="records")

    with engine.begin() as conn:
        conn.execute(upsert_sql, records)


def main():
    args = parse_args()

    database_url = os.environ["DATABASE_URL"]
    engine = create_engine(database_url)

    df = load_dataset(args.start_date, args.end_date)

    print(f"Uploading {len(df)} rows to {TABLE_NAME}")

    upload_to_neon(df, engine)

    print("Upload complete")


if __name__ == "__main__":
    main()