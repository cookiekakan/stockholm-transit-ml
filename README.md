# Stockholm Transit ML

Stockholm Transit ML is a Data Engineering/MLOps project that builds an end-to-end system for predicting delays in Stockholm public transport.

The project uses **Trafiklab** as its data source and starts with metro traffic at **Rågsved**, using line 19 as the first test case.

The main focus is not to build the most advanced model, but to build the infrastructure around it: data ingestion, validation, feature pipelines, model training, deployment, traceability, monitoring, and CI/CD.

---

## Goal

The goal is to predict **delay in seconds for an upcoming metro departure at a selected station**.

The first version uses Rågsved and line 19. A prediction is made approximately five minutes before the scheduled departure and is later compared with the actual observed delay.

This is a **regression problem**.

---

## Data sources

### Live data

**Trafiklab Realtime API**

Used for current departures and delays. Repeated realtime snapshots are collected and stored in Neon Postgres as `realtime_observations`.

**Trafiklab Trips API**

Used after a train has passed Rågsved to collect the actual departure outcome. Verified realtime departure delays are stored in `trip_outcomes` and can later be used as ground truth for monitoring and future realtime training data.

### Historical data

**Trafiklab KoDa**

KoDa provides historical GTFS Static and GTFS-Realtime data.

The project uses:

- GTFS Static for routes, trips, stops, and scheduled departure times
- GTFS-Realtime TripUpdates for historical delay observations

Historical TripUpdates are processed as hourly partitions. Hourly Silver files are combined into daily Gold datasets, and daily Gold datasets can then be combined into a multi-day training corpus.

---

## High-level architecture

```text
Historical / training

Trafiklab KoDa
historical GTFS / GTFS-RT
        |
        v
historical ingestion
        |
        v
hourly Silver
        |
        v
daily Gold
        |
        v
historical_features (Neon Postgres)
        |
        v
training pipeline
        |
        v
Hugging Face Hub
        |
        v
FastAPI inference (Render)
        |
        v
saved_predictions (Neon Postgres)
```

```text
Realtime / ground truth

Cloud Scheduler (every 5 minutes)
        |
        v
Cloud Run Job
        |
        v
Trafiklab Realtime API
        |
        v
realtime_observations (Neon Postgres)
        |
        v
pending departed trips
        |
        v
Trafiklab Trips API
        |
        v
trip_outcomes (Neon Postgres)
```

A separate realtime feature pipeline can transform current Realtime data into the canonical model feature schema and store prediction candidates in `live_features`. The `/predict/live` endpoint reads from this table. This feature pipeline is not currently part of the scheduled Cloud Run collector.

Parquet is used for local Silver and Gold data. Neon Postgres stores historical features, live features, realtime observations, trip outcomes, and saved predictions.

---

## Required system components

The project is built around six main components.

> **Status (2026-10-02):** Historical ingestion, model training, inference, scheduled realtime observation collection, realtime ground-truth collection, automatic data quality controls, and Pull Request CI are implemented. Full production traceability, automated model monitoring, and container CD from `main` are still in progress.

### A. Feature pipeline

- fetch fresh Trafiklab data
- validate missing values, duplicates, and unreasonable values
- transform data into model features
- write features to Postgres
- run on a schedule
- run in a container

### B. Training pipeline

- read features from Postgres
- retrain and evaluate the model
- register model versions and metrics in Hugging Face Hub

### C. Inference service

A containerized FastAPI service with:

```text
/
/health
/predict
/predict/live
```

The service loads a pinned model version from Hugging Face Hub and runs behind a public HTTPS endpoint on Render. `/predict` accepts explicit feature values, while `/predict/live` reads the latest matching row from `live_features`.

### D. Traceability

Each production prediction must be traceable to:

- input data and feature timestamp
- prediction timestamp
- git commit / container version
- model version

Predictions are logged in Postgres with the model version, model input values, prediction time, trip ID, service date, and predicted delay. Full traceability to the exact feature row and git/container version is still in progress.

### E. Monitoring

The system will compare predictions with the actual observed outcome, calculate error metrics over time, visualize model quality, define degradation thresholds, and include automated data-quality checks (see [Data quality monitoring](#data-quality-monitoring)).

Automated collection of actual departure outcomes is implemented through `trip_outcomes`. Production prediction-vs-outcome metrics, visualizations, and degradation alerts are still in progress.

### F. CI/CD and code review

GitHub Actions runs Ruff and pytest on Pull Requests. Automated versioned container builds from `main` are not yet implemented.

Changes to `main` are made through reviewed Pull Requests.

---

## Project structure

```text
stockholm-transit-ml/
├── .github/
│   └── workflows/
│       ├── check_realtime_running.yml
│       ├── ci.yml
│       ├── koda_ingest.yml
│       └── train-and-deploy.yml
├── data/
├── docker/
│   ├── feature-pipeline.Dockerfile
│   ├── inference.Dockerfile
│   └── realtime-collector.Dockerfile
├── docs/
├── frontend/
├── models/
├── notebooks/
├── src/
│   ├── api/
│   │   └── app.py
│   ├── features/
│   │   ├── build_features.py
│   │   └── validate_features.py
│   ├── ingestion/
│   │   ├── extract_koda.py
│   │   ├── fetch_koda.py
│   │   ├── fetch_koda_static.py
│   │   ├── fetch_realtime.py
│   │   ├── fetch_trip_details.py
│   │   └── inspect_koda.py
│   ├── pipelines/
│   │   ├── koda_daily_ingest.py
│   │   ├── load_koda_features.py
│   │   ├── monitor_historical_ingest.py
│   │   ├── monitor_realtime_ingest.py
│   │   ├── run_koda_day.py
│   │   ├── run_koda_range.py
│   │   ├── run_neon_to_hf.py
│   │   ├── run_realtime_features.py
│   │   ├── run_realtime_pipeline.py
│   │   ├── run_realtime_to_neon.py
│   │   └── run_trip_outcomes.py
│   ├── scripts/
│   │   └── show_hf_revision.py
│   ├── storage/
│   │   ├── postgres.py
│   │   └── prediction_table.py
│   ├── transformation/
│   │   ├── build_training_corpus.py
│   │   ├── build_training_dataset.py
│   │   ├── transform_koda.py
│   │   ├── transform_realtime.py
│   │   └── transform_trip_outcome.py
│   └── stockholm_transit_ml/
│       └── __init__.py
├── tests/
├── .env.example
├── .gitignore
├── pyproject.toml
├── uv.lock
└── README.md
```

The complete `data/` directory is ignored by Git. Generated datasets, raw archives, extracted protobuf files, virtual environments, and real API keys must not be committed.

---

## Setup

Clone the team repository:

```bash
git clone https://github.com/ithogskolan-aim25/team1.git
cd team1
```

Install the project dependencies:

```bash
uv sync
```

`uv sync` creates or updates the project `.venv` from `pyproject.toml` and `uv.lock`.

Create a local environment file:

```bash
cp .env.example .env
```

Fill in the following values in `.env`:

**Trafiklab API keys** (from [developer.trafiklab.se](https://developer.trafiklab.se)):

```text
GTFS_3_TRAFIKLAB_STATIC_API_KEY=
GTFS_3_TRAFIKLAB_REALTIME_API_KEY=
TRAFIKLAB_REALTIME_API_KEY=
TRAFIKLAB_KODA_API_KEY=
```

**Database** (Neon Postgres URL, from [neon.com](https://neon.com)):

```text
DATABASE_URL=
```

**Hugging Face / model config:**

```text
HF_TOKEN=
HF_MODEL_REPO=
MODEL_REVISION=
```

`MODEL_REVISION` pins the exact model version the API loads. To get the latest commit SHA:

```bash
uv run python src/scripts/show_hf_revision.py
```

Do not commit the real `.env` file.

---

## Historical KoDa pipeline

### Recommended: process one day

The normal entry point for one service date is:

```bash
uv run python src/pipelines/run_koda_day.py \
  --date YYYY-MM-DD
```

By default, the runner processes hours `0` through `23`.

Add --start-hour H --end-hour H to process a smaller range.

For each hour, the runner performs:

```text
ensure Static GTFS
      |
      v
fetch TripUpdates
      |
      v
extract .7z
      |
      v
transform protobuf
      |
      v
write hourly Silver
      |
      v
verify output
      |
      v
remove extracted protobuf files
```

If an hourly Silver file already exists, that hour is skipped. This makes the pipeline restart-safe.

After the selected hours are processed, the daily Gold training dataset is rebuilt from all available Silver partitions for that date.

### Process several days

Use the range runner to process several complete service dates:

```bash
uv run python src/pipelines/run_koda_range.py \
  --start-date YYYY-MM-DD \
  --end-date YYYY-MM-DD
```

`--start-date` and `--end-date` are inclusive.

The range runner calls `run_koda_day.py` once for each date. After a day has been processed successfully, its daily Gold dataset is transformed into the canonical feature schema and loaded into the `historical_features` table in Neon Postgres.

```text
2026-08-18 -> daily Gold -> historical_features
2026-08-19 -> daily Gold -> historical_features
2026-08-20 -> daily Gold -> historical_features
...
2026-08-24 -> daily Gold -> historical_features
```

Because each day runner is restart-safe, the same range command can be rerun after an interruption without reprocessing completed hourly Silver partitions.

### Build a multi-day corpus from existing Gold data

If all daily Gold datasets already exist, the corpus can be rebuilt without rerunning ingestion:

```bash
uv run python src/transformation/build_training_corpus.py \
  --start-date YYYY-MM-DD \
  --end-date YYYY-MM-DD
```

The output is stored under:

```text
data/gold/training/datasets/
```

The corpus builder validates that all requested daily Gold files exist, combines them, keeps `service_date`, checks cross-day training-row keys, sorts the data chronologically, and writes one Parquet training corpus.

### Run individual KoDa stages

The lower-level scripts can still be run manually for debugging.

Fetch one hour:

```bash
uv run python src/ingestion/fetch_koda.py \
  --date YYYY-MM-DD \
  --hour H
```

Extract one hour:

```bash
uv run python src/ingestion/extract_koda.py \
  --date YYYY-MM-DD \
  --hour H
```

Transform one hour:

```bash
uv run python src/transformation/transform_koda.py \
  --date YYYY-MM-DD \
  --hour H
```

Build one daily Gold dataset:

```bash
uv run python src/transformation/build_training_dataset.py \
  --date YYYY-MM-DD
```

---

## Training row definition

The current historical training row represents one eligible trip at Rågsved on line 19.

```text
Prediction time:
observation nearest 5 minutes before scheduled departure,
restricted to the configured prediction-time tolerance

Target:
final observed delay after scheduled departure

Target time:
first timestamp where the final observed delay value becomes known
```

The current prediction window is centered around five minutes before scheduled departure. Trips without a sufficiently close observation are excluded rather than trained with a substantially different prediction horizon.

The multi-day dataset includes `service_date` so trips remain identifiable across different traffic days.

---

## Realtime ingestion

Fetch one realtime snapshot:

```bash
uv run python src/ingestion/fetch_realtime.py
```

Run the current realtime Bronze-to-Silver transformation:

```bash
uv run python src/transformation/transform_realtime.py
```

Run one realtime snapshot through transformation and store it in Neon:

```bash
uv run python src/pipelines/run_realtime_to_neon.py
```

Run the complete realtime pipeline locally:

```bash
uv run python src/pipelines/run_realtime_pipeline.py
```

The complete pipeline first stores the current line 19 observations in `realtime_observations`. It then finds observed trips that have passed their scheduled departure and do not yet have a stored outcome, fetches their trip details from the Trafiklab Trips API, and writes finalized outcomes to `trip_outcomes`.

For non-canceled trips, an outcome is only finalized when Trafiklab reports verified realtime data, a realtime departure exists, and that departure is at least five minutes old. `final_delay` is the reported departure delay at Rågsved. Canceled trips are stored with no meaningful final delay after the same grace period.

In production, `docker/realtime-collector.Dockerfile` runs this combined pipeline as a Google Cloud Run Job. Google Cloud Scheduler triggers the job every five minutes. `DATABASE_URL` and `TRAFIKLAB_REALTIME_API_KEY` are supplied through a combined Google Secret Manager secret.

The separate `run_realtime_features.py` pipeline converts Realtime data into the canonical feature schema, validates it, selects observations close to five minutes before departure, and writes prediction candidates to `live_features`. This pipeline is not currently part of the scheduled Cloud Run collector.

---

## Notebook environment

Jupyter uses the project's `uv` environment.

Start Jupyter Lab with:

```bash
uv run jupyter lab
```

In VS Code, use the project interpreter:

```text
.venv/bin/python
```

---

## Load the model manually (optional)

The API loads the model automatically from Hugging Face Hub on startup (see "Start the app" below). This section is only for loading the model outside the API, for example in a notebook or for local debugging.

```python
import pickle

with open("models/model.pkl", "rb") as f:
    saved = pickle.load(f)

model = saved["model"]
predictions = model.predict(X_new)  # replace X_new with your actual input data
```

Requirements: same Python and library versions (e.g. scikit-learn) used to train the model, since pickle files are not guaranteed to be compatible across versions.

---

## Start the app

```bash
uv run uvicorn src.api.app:app --reload
```

On startup, the API downloads the pinned model version from Hugging Face Hub.

### Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/` | Simple web form for testing predictions |
| GET | `/health` | Health check |
| POST | `/predict` | Predict delay from supplied feature values |
| POST | `/predict/live` | Predict using the latest stored live features for a direction |

### Example request

```json
POST /predict
{
  "trip_id": "example-trip",
  "current_delay": 30,
  "minutes_to_departure": 5,
  "scheduled_hour": 12,
  "weekday": 4,
  "is_weekend": 0,
  "travel_direction_code": 1,
  "service_date": "2026-09-29"
}
```

Required environment variables: see [Setup](#setup).

---

## Git workflow

`main` should remain stable.

Start new work from the latest `main`:

```bash
git switch main
git pull
git switch -c feature/example
```

After making changes:

```bash
git add .
git commit -m "Describe change"
git push -u origin feature/example
```

Create a Pull Request against `main`.

At least one other team member should review the change before merge. A merged branch is considered finished; new work should normally start from a new branch based on updated `main`.

## Training features and KoDa data quality

The historical training dataset is built from Trafiklab KoDa GTFS Static and GTFS-Realtime TripUpdates data. Not every column in the Gold dataset is used directly as a model feature.

### Current training columns

| Column | Role | Description |
|---|---|---|
| `service_date` | Identifier / temporal metadata | The traffic service date for the trip. This is important when combining several days because `trip_id` should not be assumed to be globally unique across dates. |
| `trip_id` | Identifier | GTFS identifier for the specific trip. Used to group observations belonging to the same journey. |
| `stop_id` | Identifier / direction source | GTFS stop/platform ID at Rågsved. The historical feature pipeline maps the stop ID to the canonical travel direction. |
| `prediction_time` | Metadata | Timestamp of the observation selected for prediction, approximately five minutes before scheduled departure. |
| `scheduled_departure` | Temporal source | Scheduled departure time from GTFS Static. Time-based model features are derived from this column. |
| `minutes_to_departure` | Model feature | Number of minutes remaining until scheduled departure at prediction time. The current dataset only accepts observations close to five minutes before departure. |
| `current_delay` | Model feature | Delay reported by Trafiklab at prediction time, in seconds. |
| `travel_direction` | Derived metadata | Canonical direction: `towards_hagsatra` or `towards_city`. |
| `travel_direction_code` | Model feature | Numeric representation of the canonical travel direction. |
| `scheduled_hour` | Model feature | Scheduled departure hour in Europe/Stockholm local time. |
| `weekday` | Model feature | Scheduled departure weekday, where Monday is 0 and Sunday is 6. |
| `is_weekend` | Model feature | Integer flag derived from `weekday`. |
| `target_time` | Target metadata | First timestamp where the final observed delay value becomes known. |
| `final_delay` | Target | Final observed delay after scheduled departure, in seconds. This is the value the model should predict. |
| `target_minutes_after_departure` | Target metadata | Number of minutes after scheduled departure before the final delay value became known. Used for validation and later monitoring, not as model input. |

The current model uses exactly these six input features:

```text
current_delay
minutes_to_departure
scheduled_hour
weekday
is_weekend
travel_direction_code
```

Columns that describe the outcome after prediction time, such as `final_delay`, `target_time`, and `target_minutes_after_departure`, must not be used as model inputs because that would introduce data leakage.

### Current model training

The training pipeline reads only from `historical_features` in Neon Postgres. The current model is a `RandomForestRegressor` tuned with `RandomizedSearchCV`. Training and test data are split chronologically by `service_date`, and cross-validation also uses chronological service-date splits.

Evaluation includes R², MAE, RMSE, and a baseline that predicts `final_delay = current_delay`. The training pipeline saves the model and metrics locally, generates the model card, and uploads a new model version to Hugging Face Hub only when its test MAE is better than the currently published model.

Model training can be started manually through the `train-and-deploy.yml` GitHub Actions workflow.

### Prediction-time filtering

The prediction scenario is defined as making a prediction approximately five minutes before scheduled departure.

The pipeline therefore selects the observation nearest five minutes before departure, but only if it falls within the configured prediction-time tolerance. Trips without a sufficiently close observation are excluded from the training dataset.

This filtering is based on the prediction scenario, not on the size of the delay. Large positive or negative delays are kept when they appear to be valid observations, because unusual delays are important examples for the model.

### Duplicate handling in KoDa data

Duplicate handling is currently implemented in the historical KoDa pipeline.

Within each hourly KoDa transformation, observations are identified by:

```text
trip_id + stop_id + timestamp
```

Before removing duplicates, the pipeline checks whether the same key contains different delay values.

If conflicting values are found for the same trip, stop, and timestamp, the pipeline raises a data-quality error instead of arbitrarily selecting one value.

If repeated observations contain the same information, they are treated as duplicates and one copy is kept.

The same duplicate check is also performed after multiple hourly Silver partitions are combined into a daily Gold dataset. This is necessary because the same realtime observation can appear around the boundary between two hourly KoDa archives.

In simplified form:

```text
KoDa protobuf observations
        |
        v
check conflicting duplicates
        |
        v
remove repeated observations
        |
        v
hourly Silver
        |
        v
combine hourly partitions
        |
        v
check/remove duplicates across hour boundaries
        |
        v
daily Gold
```

The separate realtime feature pipeline uses the canonical feature validator to reject missing critical values, invalid numeric values, unknown directions, and duplicate observations. The scheduled realtime collector stores repeated snapshots as a time series in `realtime_observations`, where `trip_id + stop_id + source_timestamp` is used as the unique observation key.


## Data quality monitoring

Monitors the data ingested in Neon tables historical_features and realtime_observations.

### Historical data checks

Job runs every morning after KoDa ingest (daily) is completed.

Checks that: 

- number of rows ingested is reasonable (+- 25% of 14 day average)
  Days with 0 rows are already caught by GitHub Action koda ingest (daily) and are ignored here.
- current_delay is at most 1 hour
- minutes_to_departure is between 4.4 - 5.6 minutes before departure.

If a check fails, the script exits with a non-zero status code and triggers an alert.

```bash
uv run python src/pipelines/monitor_historical_ingest.py


```

### Realtime data checks

Data lands every five minutes, and control job runs every morning. 

Checks that: 

- Data is collected every five minutes. The check runs once every morning and looks at the last 24 hours.

If none are found, it exits with a non-zero status code and triggers an alert.

```bash
uv run python src/pipelines/monitor_realtime_ingest.py
```


---

## Definition of Done

A ticket is complete when:

- the implementation works
- relevant tests are updated
- code is pushed to a feature branch
- a Pull Request is created
- at least one other team member has reviewed the change
- relevant documentation is updated
- the change is merged into `main`
- the ticket is moved to `Done`

---

## Technical platform

| Component | Service |
|---|---|
| Code, Pull Requests and CI | GitHub / GitHub Actions |
| Database | Neon Postgres |
| Model registry | Hugging Face Hub |
| Inference service | FastAPI |
| Inference deployment | Render |
| Realtime job execution | Google Cloud Run Jobs |
| Realtime scheduling | Google Cloud Scheduler |
| Container registry | Google Artifact Registry |
| Secrets for realtime job | Google Secret Manager |
| Containers | Docker |
| Data source | Trafiklab |

---

## Project period

The project runs from **August 25 to October 8, 2026**.

The work is organized in sprints using GitHub Projects, Pull Requests, code reviews, sprint planning, sprint reviews, and retrospectives.
