import logging, time
from fetch_realtime import main


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

logger = logging.getLogger(__name__)


if __name__ == "__main__":
    while True:
        try:
            main()
        except Exception:
            logger.exception("Fetch failed")

        time.sleep(60)