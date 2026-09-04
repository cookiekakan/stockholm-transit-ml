from datetime import date, timedelta
from pathlib import Path
import subprocess, sys


PROJECT_ROOT = Path(__file__).resolve().parents[2]

RANGE_SCRIPT = (
    PROJECT_ROOT
    / "src/pipelines/run_koda_range.py"
)

#UPLOAD_SCRIPT = (
#    PROJECT_ROOT
#    / "src/pipelines/lhz_upload_to_neon.py"
#)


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
    today = date.today()

    start_date = today - timedelta(days=2)
    end_date = today - timedelta(days=1)

    start_str = start_date.strftime("%Y-%m-%d")
    end_str = end_date.strftime("%Y-%m-%d")

    run_script(
        RANGE_SCRIPT,
        "--start-date",
        start_str,
        "--end-date",
        end_str,
    )

#    run_script(
#        UPLOAD_SCRIPT,
#        "--start-date",
#        start_str,
#        "--end-date",
#        end_str,
#    )


if __name__ == "__main__":
    main()