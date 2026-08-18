from datetime import datetime
from pathlib import Path
import requests

URL = "https://transport.integration.sl.se/v1/sites?expand=true"
RAW_DIR = Path("data/raw/sites")

def main():
    response = requests.get(URL, timeout=30)
    response.raise_for_status()

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = RAW_DIR / f"sites_{timestamp}.json"

    output_path.write_text(response.text, encoding="utf-8")

    print(f"Saved data to {output_path}")

if __name__ == "__main__":
    main()
