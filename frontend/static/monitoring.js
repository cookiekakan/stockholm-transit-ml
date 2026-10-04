const SVG_NS = "http://www.w3.org/2000/svg";


function byId(id) {
    return document.getElementById(id);
}


function setText(id, value) {
    byId(id).textContent = (
        value ?? "—"
    );
}


function formatDateTime(value) {
    if (!value) {
        return "—";
    }

    return new Intl.DateTimeFormat(
        "sv-SE",
        {
            timeZone: "Europe/Stockholm",
            dateStyle: "medium",
            timeStyle: "short",
        }
    ).format(new Date(value));
}


function formatNumber(value, digits = 0) {
    if (
        value === null
        || value === undefined
    ) {
        return "—";
    }

    return Number(value).toFixed(
        digits
    );
}


function formatSeconds(value) {
    if (
        value === null
        || value === undefined
    ) {
        return "—";
    }

    return `${Number(value).toFixed(2)} s`;
}


function statusClass(status) {
    const normalized = String(
        status || "unknown"
    )
        .toLowerCase()
        .replaceAll("_", "-");

    if (
        normalized === "ok"
        || normalized === "success"
        || normalized === "healthy"
    ) {
        return "status-ok";
    }

    if (
        normalized === "warning"
        || normalized === "incomplete"
        || normalized === "stale"
        || normalized === "partial"
        || normalized === "insufficient-data"
    ) {
        return "status-warning";
    }

    if (
        normalized === "failed"
        || normalized === "degraded"
    ) {
        return "status-error";
    }

    return "status-neutral";
}


function setStatus(id, status) {
    const element = byId(id);

    element.textContent = (
        status || "NO DATA"
    );

    element.className = (
        `status-badge ${statusClass(status)}`
    );
}


function renderModel(data) {
    const latest = data.latest;

    setStatus(
        "model-status",
        data.model_status
        ?? data.status
        ?? "NO_DATA"
    );

    if (!latest) {
        return;
    }

    setText(
        "model-mae",
        formatSeconds(latest.model_mae)
    );

    setText(
        "naive-mae",
        formatSeconds(latest.naive_mae)
    );

    setText(
        "model-bias",
        formatSeconds(latest.bias)
    );

    setText(
        "scored-trips",
        latest.scored_trips
    );

    setText(
        "model-service-date",
        latest.service_date
    );
}


function renderIngestion(data) {
    const ingestion = (
        data.realtime_ingestion
    );

    if (!ingestion) {
        setStatus(
            "ingestion-status",
            "NO_DATA"
        );
        return;
    }

    setStatus(
        "ingestion-status",
        ingestion.status
    );

    setText(
        "rows-24h",
        ingestion.rows_last_24h
    );

    setText(
        "last-ingestion",
        formatDateTime(
            ingestion.last_ingested_at
        )
    );
}


function renderPipeline(data) {
    const pipeline = (
        data.realtime_pipeline
    );

    if (!pipeline) {
        setStatus(
            "pipeline-status",
            "NO_DATA"
        );
        return;
    }

    setStatus(
        "pipeline-status",
        pipeline.health_status
            ?? pipeline.status
    );

    setText(
        "pipeline-run",
        formatDateTime(
            pipeline.finished_at
            ?? pipeline.started_at
        )
    );

    setText(
        "pipeline-runtime",
        formatSeconds(
            pipeline.runtime_seconds
        )
    );

    setText(
        "pipeline-observations",
        pipeline.observations_stored
    );

    setText(
        "pipeline-features",
        pipeline.live_features_stored
    );

    setText(
        "pipeline-outcomes",
        pipeline.outcomes_finalized
    );
}


function renderKoda(data) {
    const koda = data.koda_pipeline;

    if (!koda) {
        setStatus(
            "koda-status",
            "NO_DATA"
        );
        return;
    }

    setStatus(
        "koda-status",
        koda.status
    );

    setText(
        "koda-date",
        koda.service_date
    );

    setText(
        "koda-features",
        koda.feature_rows
    );

    setText(
        "koda-hours",
        `${koda.hours_total ?? 0} / 24`
    );

    setText(
        "koda-failed",
        koda.hours_failed ?? 0
    );

    setText(
        "koda-updated",
        formatDateTime(
            koda.last_updated_at
        )
    );
}


function svgElement(name, attributes = {}) {
    const element = document.createElementNS(
        SVG_NS,
        name
    );

    Object.entries(attributes).forEach(
        ([key, value]) => {
            element.setAttribute(
                key,
                value
            );
        }
    );

    return element;
}


function renderChart(history) {
    const svg = byId("mae-chart");
    const title = byId("chart-title");

    svg.replaceChildren();

    if (
        !history
        || history.length === 0
    ) {
        title.textContent = "MAE over time";

        const text = svgElement(
            "text",
            {
                x: 400,
                y: 150,
                "text-anchor": "middle",
                class: "chart-empty",
            }
        );

        text.textContent = (
            "Ingen monitoring-historik ännu"
        );

        svg.appendChild(text);
        return;
    }

    if (history.length === 1) {
        const row = history[0];

        title.textContent = (
            `Prediction quality — ${row.service_date}`
        );

        const modelMae = Number(
            row.model_mae
        );

        const naiveMae = Number(
            row.naive_mae
        );

        const maxValue = Math.max(
            modelMae,
            naiveMae,
            1
        );

        const barStart = 190;
        const maxBarWidth = 500;

        const modelWidth = (
            modelMae
            / maxValue
            * maxBarWidth
        );

        const naiveWidth = (
            naiveMae
            / maxValue
            * maxBarWidth
        );

        const modelLabel = svgElement(
            "text",
            {
                x: 40,
                y: 95,
                class: "single-bar-label",
            }
        );

        modelLabel.textContent = "Model MAE";

        svg.appendChild(modelLabel);

        svg.appendChild(
            svgElement(
                "rect",
                {
                    x: barStart,
                    y: 70,
                    width: modelWidth,
                    height: 38,
                    rx: 8,
                    class: "single-bar-model",
                }
            )
        );

        const modelValue = svgElement(
            "text",
            {
                x: barStart + modelWidth + 12,
                y: 95,
                class: "single-bar-value",
            }
        );

        modelValue.textContent = (
            `${modelMae.toFixed(2)} s`
        );

        svg.appendChild(modelValue);

        const naiveLabel = svgElement(
            "text",
            {
                x: 40,
                y: 175,
                class: "single-bar-label",
            }
        );

        naiveLabel.textContent = (
            "Naive baseline"
        );

        svg.appendChild(naiveLabel);

        svg.appendChild(
            svgElement(
                "rect",
                {
                    x: barStart,
                    y: 150,
                    width: naiveWidth,
                    height: 38,
                    rx: 8,
                    class: "single-bar-naive",
                }
            )
        );

        const naiveValue = svgElement(
            "text",
            {
                x: barStart + naiveWidth + 12,
                y: 175,
                class: "single-bar-value",
            }
        );

        naiveValue.textContent = (
            `${naiveMae.toFixed(2)} s`
        );

        svg.appendChild(naiveValue);

        return;
    }

    title.textContent = "MAE over time";

    const width = 800;
    const height = 300;

    const padding = {
        left: 58,
        right: 24,
        top: 24,
        bottom: 48,
    };

    const values = history.flatMap(
        (row) => [
            Number(row.model_mae),
            Number(row.naive_mae),
        ]
    ).filter(Number.isFinite);

    if (values.length === 0) {
        return;
    }

    const maxValue = Math.max(
        ...values,
        1
    ) * 1.15;

    const chartWidth = (
        width
        - padding.left
        - padding.right
    );

    const chartHeight = (
        height
        - padding.top
        - padding.bottom
    );

    function x(index) {
        return (
            padding.left
            + (
                index
                / (history.length - 1)
            ) * chartWidth
        );
    }

    function y(value) {
        return (
            padding.top
            + chartHeight
            - (
                Number(value)
                / maxValue
            ) * chartHeight
        );
    }

    for (let i = 0; i <= 4; i += 1) {
        const value = (
            maxValue * i / 4
        );

        const yPos = y(value);

        svg.appendChild(
            svgElement(
                "line",
                {
                    x1: padding.left,
                    x2: width - padding.right,
                    y1: yPos,
                    y2: yPos,
                    class: "chart-grid-line",
                }
            )
        );

        const label = svgElement(
            "text",
            {
                x: padding.left - 10,
                y: yPos + 4,
                "text-anchor": "end",
                class: "chart-axis-label",
            }
        );

        label.textContent = (
            `${Math.round(value)} s`
        );

        svg.appendChild(label);
    }

    const modelPoints = history.map(
        (row, index) => (
            `${x(index)},${y(row.model_mae)}`
        )
    ).join(" ");

    const naivePoints = history.map(
        (row, index) => (
            `${x(index)},${y(row.naive_mae)}`
        )
    ).join(" ");

    svg.appendChild(
        svgElement(
            "polyline",
            {
                points: naivePoints,
                class:
                    "chart-line chart-line-naive",
            }
        )
    );

    svg.appendChild(
        svgElement(
            "polyline",
            {
                points: modelPoints,
                class:
                    "chart-line chart-line-model",
            }
        )
    );

    history.forEach(
        (row, index) => {
            svg.appendChild(
                svgElement(
                    "circle",
                    {
                        cx: x(index),
                        cy: y(row.naive_mae),
                        r: 4,
                        class:
                            "chart-point chart-point-naive",
                    }
                )
            );

            svg.appendChild(
                svgElement(
                    "circle",
                    {
                        cx: x(index),
                        cy: y(row.model_mae),
                        r: 4,
                        class:
                            "chart-point chart-point-model",
                    }
                )
            );

            const shouldLabel = (
                history.length <= 8
                || index === 0
                || index === history.length - 1
            );

            if (shouldLabel) {
                const label = svgElement(
                    "text",
                    {
                        x: x(index),
                        y: height - 18,
                        "text-anchor": "middle",
                        class:
                            "chart-axis-label",
                    }
                );

                label.textContent = (
                    row.service_date
                );

                svg.appendChild(label);
            }
        }
    );
}

async function loadMonitoring() {
    try {
        const response = await fetch(
            "/api/monitoring"
        );

        if (!response.ok) {
            throw new Error(
                `API error ${response.status}`
            );
        }

        const data = await response.json();

        renderModel(data);
        renderIngestion(data);
        renderPipeline(data);
        renderKoda(data);
        renderChart(data.history);
    } catch (err) {
        console.error(err);

        const error = byId(
            "monitoring-error"
        );

        error.textContent = (
            "Kunde inte hämta monitoring-data."
        );

        error.classList.remove(
            "hidden"
        );
    }
}


loadMonitoring();
