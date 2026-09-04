import argparse
import sys
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Makes imports from src/... work when this file is executed directly.
sys.path.insert(0, str(PROJECT_ROOT))


from src.features.build_features import (
    build_koda_features,
    add_model_features,
)

from src.features.validate_features import (
    validate_features,
)

from src.storage.postgres import (
    ensure_historical_features_table,
    insert_historical_features,
)


def parse_args():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        required=True,
        help="Path to KoDa Gold/Corpus Parquet file.",
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional number of rows to upload.",
    )

    return parser.parse_args()


def main():
    args = parse_args()

    input_path = PROJECT_ROOT / args.input

    print(f"Reading: {input_path}")

    df = pd.read_parquet(input_path)

    print(f"Loaded {len(df)} rows.")

    # KoDa -> canonical representation
    df = build_koda_features(df)

    # Validate canonical data before database storage
    validate_features(
        df,
        source_name="KoDa",
    )

    # Add the shared model features
    df = add_model_features(df)

    # For our first integration test we only send a few rows.
    if args.limit is not None:
        df = df.head(args.limit)

    ensure_historical_features_table()

    insert_historical_features(df)

    print("Upload finished.")


if __name__ == "__main__":
    main()