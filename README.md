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

Used for current departures and delays. The live pipeline will later provide features to the deployed prediction service.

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
multi-day training corpus
        |
        +----------------------+
        |                      |
        v                      |
training pipeline              |
        |                      |
        v                      |
Hugging Face Hub               |
                               |
Trafiklab Realtime API         |
        |                      |
        v                      |
validation + features          |
        |                      |
        v                      |
Neon / Supabase Postgres ------+
        |
        v
FastAPI inference
        |
        v
prediction log
        |
        v
actual outcome
        |
        v
monitoring
```

Parquet is currently used for local Silver and Gold development data. Cloud-hosted Postgres will become the central store for production features, predictions, and traceability.

---

## Required system components

The project is built around six main components.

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

A containerized FastAPI service with at least:

```text
/predict
/health
```

The service will load a versioned model, read current features, return a prediction, and run behind a public HTTPS endpoint.

### D. Traceability

Each production prediction must be traceable to:

- input data and feature timestamp
- prediction timestamp
- git commit / container version
- model version

Predictions will be logged in Postgres.

### E. Monitoring

The system will compare predictions with the actual observed outcome, calculate error metrics over time, visualize model quality, define degradation thresholds, and include automated data-quality checks.

### F. CI/CD and code review

GitHub Actions will run tests and linting on Pull Requests and build versioned container images from `main`.

Changes to `main` are made through reviewed Pull Requests.

---

## Current status

Working historical data pipeline:

- Trafiklab KoDa GTFS Static and TripUpdates ingestion
- automatic Static GTFS bootstrap when a date is missing
- hourly KoDa downloads with retry handling
- cross-platform `.7z` extraction through Python dependencies
- GTFS-Realtime protobuf parsing
- automatic mapping of Rågsved and line 19 through GTFS Static
- duplicate and conflicting-observation checks
- empty traffic hours handled as valid empty Silver partitions
- hourly Silver Parquet output
- automatic cleanup of extracted protobuf files after successful transformation
- restart-safe daily orchestration
- daily Gold training datasets
- multi-day Gold training corpus generation
- explicit `service_date` for multi-day data
- prediction observations constrained to approximately five minutes before departure
- target based on the final observed delay after scheduled departure

A seven-day historical training corpus has been successfully created with approximately 1,600 eligible trips.

Also working:

- Trafiklab Realtime API access
- initial realtime ingestion and Bronze/Silver transformation
- shared GitHub workflow with feature branches, Pull Requests, and code review
- Python environment managed with `uv`

---

## Current priority

```text
1. Train and evaluate the first baseline model
2. Create Neon or Supabase Postgres
3. Define the shared live/historical feature schema
4. Build feature pipeline -> Postgres
5. Containerize and schedule the feature pipeline
6. Build training pipeline -> Hugging Face Hub
7. Build FastAPI inference -> Render
8. Add prediction logging and full traceability
9. Add actual-outcome monitoring
10. Complete CI/CD, tests, and automated data-quality checks
```

---

## Project structure

```text
stockholm-transit-ml/
├── data/
│   ├── raw/
│   │   └── koda/
│   ├── silver/
│   │   └── koda/
│   └── gold/
│       └── training/
│           └── datasets/
├── docs/
├── notebooks/
├── src/
│   ├── ingestion/
│   │   ├── fetch_realtime.py
│   │   ├── run_realtime_collector.py
│   │   ├── fetch_koda.py
│   │   ├── fetch_koda_static.py
│   │   └── extract_koda.py
│   ├── pipelines/
│   │   ├── run_koda_day.py
│   │   └── run_koda_range.py
│   ├── transformation/
│   │   ├── transform_realtime.py
│   │   ├── transform_koda.py
│   │   ├── build_training_dataset.py
│   │   └── build_training_corpus.py
│   └── stockholm_transit_ml/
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

Add your Trafiklab keys to `.env`.

KoDa expects:

```text
TRAFIKLAB_KODA_API_KEY=your_key_here
```

Do not commit the real `.env` file.

---

## Historical KoDa pipeline

### Recommended: process one day

The normal entry point for one service date is:

```bash
uv run python src/pipelines/run_koda_day.py \
  --date 2026-08-20
```

By default, the runner processes hours `0` through `23`.

A smaller range can be selected for testing or recovery:

```bash
uv run python src/pipelines/run_koda_day.py \
  --date 2026-08-20 \
  --start-hour 7 \
  --end-hour 13
```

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
  --start-date 2026-08-18 \
  --end-date 2026-08-24
```

`--start-date` and `--end-date` are inclusive.

The range runner calls `run_koda_day.py` once for each date. After all requested days are available, it builds the combined multi-day training corpus.

```text
2026-08-18 -> daily Gold
2026-08-19 -> daily Gold
2026-08-20 -> daily Gold
...
2026-08-24 -> daily Gold
                  |
                  v
          multi-day corpus
```

Because each day runner is restart-safe, the same range command can be rerun after an interruption without reprocessing completed hourly Silver partitions.

### Build a multi-day corpus from existing Gold data

If all daily Gold datasets already exist, the corpus can be rebuilt without rerunning ingestion:

```bash
uv run python src/transformation/build_training_corpus.py \
  --start-date 2026-08-18 \
  --end-date 2026-08-24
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
  --date 2026-08-20 \
  --hour 9
```

Extract one hour:

```bash
uv run python src/ingestion/extract_koda.py \
  --date 2026-08-20 \
  --hour 9
```

Transform one hour:

```bash
uv run python src/transformation/transform_koda.py \
  --date 2026-08-20 \
  --hour 9
```

Build one daily Gold dataset:

```bash
uv run python src/transformation/build_training_dataset.py \
  --date 2026-08-20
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

Run the realtime collector:

```bash
uv run python src/ingestion/run_realtime_collector.py
```

Run the current realtime Bronze-to-Silver transformation:

```bash
uv run python src/transformation/transform_realtime.py
```

The realtime pipeline will later be aligned with the historical feature schema and connected to Postgres.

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
## Load the Model

The trained model is saved as a pickle file (`model_version.pkl`). To load and use it:

```python
import pickle

#Load the model
with open("model_version.pkl", "rb") as f:
    model = pickle.load(f)

# Use the model for predictions. Example usage — replace X_new with your actual input data
predictions = model.predict(X_new)
```

### Requirements
- Make sure you're using the same Python and library versions (e.g. scikit-learn) that were used to train the model — pickle files are not guaranteed to be compatible across different versions.
- The `model_version.pkl` file must be in the same directory as your script, or provide the full path:

```python
with open("path/to/model_version.pkl", "rb") as f:
    model = pickle.load(f)
```

To run a script that loads the model, use `uv run`:

```bash
uv run python models/model_version.py
```
---
## Start the app

From terminal:

```bash
uv run uvicorn src.api.app:app --reload
```

## Example schema

current_delay: float
minutes_to_departure: float
scheduled_hour: int
weekday: int
travel_direction_code: int
is_weekend: int

## Endpoints
GET /health
POST /predict


### Requirements
HF_TOKEN in .env file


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
| `stop_id` | Identifier / possible categorical feature | GTFS stop/platform ID at Rågsved. It can later be used to distinguish platform or direction. |
| `prediction_time` | Metadata | Timestamp of the observation selected for prediction, approximately five minutes before scheduled departure. |
| `scheduled_departure` | Temporal source | Scheduled departure time from GTFS Static. Time-based model features such as hour or weekday can be derived from this column. |
| `minutes_to_departure` | Model feature | Number of minutes remaining until scheduled departure at prediction time. The current dataset only accepts observations close to five minutes before departure. |
| `current_delay` | Model feature | Delay reported by Trafiklab at prediction time, in seconds. |
| `target_time` | Target metadata | First timestamp where the final observed delay value becomes known. |
| `final_delay` | Target | Final observed delay after scheduled departure, in seconds. This is the value the model should predict. |
| `target_minutes_after_departure` | Target metadata | Number of minutes after scheduled departure before the final delay value became known. Used for validation and later monitoring, not as model input. |

Additional model features can be derived from the existing timestamps, for example:

```text
scheduled_hour
scheduled_minute
weekday
is_weekend
```

Columns that describe the outcome after prediction time, such as `final_delay`, `target_time`, and `target_minutes_after_departure`, must not be used as model inputs because that would introduce data leakage.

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

These duplicate checks currently apply specifically to the KoDa historical pipeline. The realtime production pipeline will use corresponding validation rules when its feature schema is aligned with the historical pipeline.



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
| Code, PRs and CI/CD | GitHub |
| Database | Neon or Supabase Postgres |
| Model registry | Hugging Face Hub |
| Inference service | FastAPI |
| Deployment | Render |
| Containers | Docker |
| Data source | Trafiklab |
| Feature store | Hopsworks, optional |

---

## Project period

The project runs from **August 25 to October 8, 2026**.

The work is organized in sprints using GitHub Projects, Pull Requests, code reviews, sprint planning, sprint reviews, and retrospectives.
