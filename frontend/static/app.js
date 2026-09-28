const form = document.getElementById("prediction-form");
const result = document.getElementById("result");
const prediction = document.getElementById("prediction");
const error = document.getElementById("error");

form.addEventListener("submit", async (event) => {
    event.preventDefault();

    result.classList.add("hidden");
    error.textContent = "";

    const weekday = Number(
        document.getElementById("weekday").value
    );

    const data = {
        trip_id: document.getElementById("trip_id").value,

        current_delay: Number(
            document.getElementById("current_delay").value
        ),

        minutes_to_departure: Number(
            document.getElementById("minutes_to_departure").value
        ),

        scheduled_hour: Number(
            document.getElementById("scheduled_hour").value
        ),

        weekday: weekday,

        is_weekend: weekday >= 5 ? 1 : 0,

        travel_direction_code: Number(
            document.getElementById(
                "travel_direction_code"
            ).value
        ),
    };

    try {
        const response = await fetch("/predict", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
            },
            body: JSON.stringify(data),
        });

        if (!response.ok) {
            throw new Error(
                `API error: ${response.status}`
            );
        }

        const responseData = await response.json();

        prediction.textContent =
            `${responseData.prediction.toFixed(1)} sek`;

        result.classList.remove("hidden");
    } catch (err) {
        error.textContent =
            "Kunde inte hämta prediction.";
        console.error(err);
    }
});