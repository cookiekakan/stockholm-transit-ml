const buttons = document.querySelectorAll(
    ".direction-button"
);

const result = document.getElementById(
    "prediction-result"
);

const loading = document.getElementById(
    "loading"
);

const error = document.getElementById(
    "error"
);

const resultDirection = document.getElementById(
    "result-direction"
);

const scheduledDepartureTime = document.getElementById(
    "scheduled-departure-time"
);

const predictionValue = document.getElementById(
    "prediction-value"
);

const tripId = document.getElementById(
    "trip-id"
);

const scheduledDeparture = document.getElementById(
    "scheduled-departure"
);

const predictionTime = document.getElementById(
    "prediction-time"
);

const dataAge = document.getElementById(
    "data-age"
);


function formatDateTime(value) {
    if (!value) {
        return "—";
    }

    const date = new Date(value);

    return new Intl.DateTimeFormat(
        "sv-SE",
        {
            timeZone: "Europe/Stockholm",
            dateStyle: "medium",
            timeStyle: "medium",
        }
    ).format(date);
}

function formatTime(value) {
    const date = new Date(value);

    return new Intl.DateTimeFormat("sv-SE", {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
    }).format(date);
}

function formatAge(value) {
    if (!value) {
        return "—";
    }

    const timestamp = new Date(value);
    const seconds = Math.max(
        0,
        Math.round(
            (Date.now() - timestamp.getTime())
            / 1000
        )
    );

    if (seconds < 60) {
        return `${seconds} sekunder`;
    }

    const minutes = Math.round(
        seconds / 60
    );

    if (minutes < 60) {
        return `${minutes} minuter`;
    }

    const hours = Math.round(
        minutes / 60
    );

    return `${hours} timmar`;
}


function formatDelay(value) {
    const seconds = Math.round(
        Number(value)
    );

    if (seconds === 0) {
        return "I tid";
    }

    const sign = seconds > 0 ? "+" : "−";
    const absoluteSeconds = Math.abs(seconds);
    const minutes = Math.floor(absoluteSeconds / 60);
    const remainingSeconds = absoluteSeconds % 60;

    
    if (minutes > 0) {
        return `${sign}${minutes}.${remainingSeconds.toString().padStart(2, "0")} min`;
    }

    return `${sign}${remainingSeconds} sek`;
}


function setLoading(isLoading) {
    loading.classList.toggle(
        "hidden",
        !isLoading
    );

    buttons.forEach((button) => {
        button.disabled = isLoading;
    });
}


async function predict(direction, label) {
    error.classList.add("hidden");
    result.classList.add("hidden");

    setLoading(true);

    try {
        const response = await fetch(
            "/predict/live",
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({
                    travel_direction_code: direction,
                }),
            }
        );

        if (!response.ok) {
            let detail = "";

            try {
                const data = await response.json();
                detail = data.detail || "";
            } catch {
                detail = "";
            }

            throw new Error(
                detail
                || `API error ${response.status}`
            );
        }

        const data = await response.json();

        resultDirection.textContent = label;

        scheduledDepartureTime.textContent = (
            formatTime(data.scheduled_departure)
        );

        predictionValue.textContent = (
            formatDelay(data.prediction)
        );

        tripId.textContent = (
            data.trip_id || "—"
        );

        scheduledDeparture.textContent = (
            formatDateTime(
                data.scheduled_departure
            )
        );

        predictionTime.textContent = (
            formatDateTime(
                data.prediction_time
            )
        );

        dataAge.textContent = (
            formatAge(
                data.prediction_time
            )
        );

        result.classList.remove(
            "hidden"
        );
    } catch (err) {
        console.error(err);

        error.textContent = (
            `Kunde inte skapa prediction: `
            + err.message
        );

        error.classList.remove(
            "hidden"
        );
    } finally {
        setLoading(false);
    }
}


buttons.forEach((button) => {
    button.addEventListener(
        "click",
        () => {
            predict(
                Number(
                    button.dataset.direction
                ),
                button.dataset.label
            );
        }
    );
});
