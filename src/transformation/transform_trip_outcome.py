import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]

RAGSVED_AREA_ID = "740021713"
STOCKHOLM_TZ = "Europe/Stockholm"

FINALIZATION_GRACE = timedelta(minutes=5)


def stockholm_timestamp_to_utc(value):
    if value is None:
        return None

    timestamp = pd.Timestamp(value)

    if timestamp.tzinfo is None:
        timestamp = timestamp.tz_localize(
            STOCKHOLM_TZ,
            ambiguous="raise",
            nonexistent="raise",
        )

    return timestamp.tz_convert("UTC")


def transform_trip_outcome(raw_file):
    raw_file = Path(raw_file)

    if not raw_file.is_absolute():
        raw_file = PROJECT_ROOT / raw_file

    if not raw_file.exists():
        raise FileNotFoundError(
            f"Trip raw file does not exist: {raw_file}"
        )

    with raw_file.open(
        "r",
        encoding="utf-8",
    ) as file:
        raw_data = json.load(file)

    trip_id = raw_data["trip_id"]
    start_date = raw_data["start_date"]

    calls = raw_data["data"].get("calls", [])

    ragsved_call = None

    for call in calls:
        stop = call.get("stop", {})

        if str(stop.get("area_id")) == RAGSVED_AREA_ID:
            ragsved_call = call
            break

    if ragsved_call is None:
        raise ValueError(
            f"Trip {trip_id} has no Rågsved call."
        )

    scheduled_departure = stockholm_timestamp_to_utc(
        ragsved_call.get("scheduledDeparture")
    )

    realtime_departure = stockholm_timestamp_to_utc(
        ragsved_call.get("realtimeDeparture")
    )

    canceled = bool(
        ragsved_call.get("departureCanceled", False)
    )

    is_realtime = ragsved_call.get("is_realtime")

    now = datetime.now(UTC)

    # Canceled trips have no meaningful final delay.
    if canceled:
        if scheduled_departure > now - FINALIZATION_GRACE:
            print(
                f"Trip {trip_id} is canceled but "
                "not ready for finalization yet."
            )
            return None

        final_delay = None

    else:
        # We only accept verified realtime data as ground truth.
        # if is_realtime is not True:
        #     print(
        #         f"Trip {trip_id} has no verified realtime outcome."
        #     )
        #     return None

        if realtime_departure is None:
            print(
                f"Trip {trip_id} has no realtime departure yet."
            )
            return None

        if realtime_departure > now - FINALIZATION_GRACE:
            print(
                f"Trip {trip_id} has not been gone "
                "long enough to finalize."
            )
            return None

        final_delay = int((realtime_departure.timestamp() - scheduled_departure.timestamp()))

        if final_delay is None:
            print(
                f"Trip {trip_id} has no departure delay."
            )
            return None

    df = pd.DataFrame(
        [
            {
                "trip_id": str(trip_id),
                "start_date": pd.to_datetime(
                    start_date
                ).date(),
                "stop_id": str(
                    ragsved_call["stop"]["id"]
                ),
                "scheduled_departure": scheduled_departure,
                "realtime_departure": realtime_departure,
                "final_delay": final_delay,
                "canceled": canceled,
                "is_realtime": is_realtime,
                "source": "trafiklab_trips",
            }
        ]
    )

    print(
        f"Finalized trip {trip_id}: "
        f"delay={final_delay}, "
        f"canceled={canceled}"
    )

    return df
