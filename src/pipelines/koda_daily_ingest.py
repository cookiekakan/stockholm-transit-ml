import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[2]

RANGE_SCRIPT = (
    PROJECT_ROOT
    / "src/pipelines/run_koda_range.py"
)



def run_script(script, *args):
    command = [
        sys.executable,
        str(script),
        *args,
    ]

    print()
    print("Running:", " ".join(command))

    subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        check=True,
    )


def main():
    today = datetime.now(
        ZoneInfo("Europe/Stockholm")
        ).date()

    start_date = today - timedelta(days=2)
    end_date = today - timedelta(days=1)

    start_str = start_date.isoformat()
    end_str = end_date.isoformat()

    run_script(
        RANGE_SCRIPT,
        "--start-date",
        start_str,
        "--end-date",
        end_str,
    )


if __name__ == "__main__":
    main()