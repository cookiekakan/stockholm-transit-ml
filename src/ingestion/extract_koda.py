import argparse
import shutil
from pathlib import Path

import py7zr

RAW_DIR = Path("data/raw/koda")
UNPACKED_DIR = RAW_DIR / "unpacked"


def parse_args():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--date",
        required=True,
        help="Date in YYYY-MM-DD format",
    )

    parser.add_argument(
        "--hour",
        type=int,
        choices=range(24),
        help="Hour from 0 to 23",
    )

    return parser.parse_args()


def main():
    args = parse_args()

    date = args.date
    hour = args.hour

    archive = (
        RAW_DIR
        / f"sl_tripupdates_{date}_{hour:02d}.7z"
    )

    output_dir = (
        UNPACKED_DIR
        / f"{date}_{hour:02d}"
    )

    if not archive.exists():
        raise FileNotFoundError(
            f"Archive not found: {archive}"
        )

    if output_dir.exists():
        print(
            f"Removing old extracted data: {output_dir}"
        )
        shutil.rmtree(output_dir)

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    with py7zr.SevenZipFile(
        archive,
        mode="r",
    ) as archive_file:
        archive_file.extractall(
            path=output_dir
        )

    print(f"Extracted: {archive}")
    print(f"Output: {output_dir}")


if __name__ == "__main__":
    main()