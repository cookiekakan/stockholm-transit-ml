# Stockholm Transit ML

Stockholm Transit ML is a Data Engineering/MLOps project that builds an end-to-end system for predicting delays in Stockholm public transport.

The project uses **Trafiklab** as its data source and starts with metro traffic at **Rågsved**, using line 19 as the first test case.

The main focus is not to build the most advanced model, but to build the infrastructure around it: data ingestion, validation, feature pipelines, retraining, deployment, traceability, monitoring, and CI/CD.

---

## Goal

The goal is to predict **delay in seconds for an upcoming metro departure at a selected station**.

The first version uses Rågsved as the test station. A prediction is made approximately five minutes before the scheduled departure and can later be compared with the actual observed delay.

This is a **regression problem**.

---

## Data sources

### Live data

**Trafiklab Realtime API**

Used for continuous collection of current departures and delays.

Data is fetched through an HTTP API and stored as timestamped snapshots.

### Historical data

**Trafiklab KoDa**

KoDa contains historical GTFS Static and GTFS-Realtime data. The project uses historical **SL TripUpdates** together with GTFS Static data to build training data.

Historical TripUpdates are downloaded as hourly archives. The archives are extracted, filtered to Rågsved and line 19, transformed into Silver Parquet files, and then combined when the Gold training dataset is built.

Historical and live data will be transformed into a shared tabular schema.

---

## High-level architecture

```text
                Trafiklab KoDa
                historical GTFS-RT
                       |
                       v
                historical ingestion
                       |
                       v
Trafiklab Realtime API
        |
        v
    live ingestion
        |
        v
   data validation
        |
        v
   Bronze / Silver
        |
        v
    feature table
        |
        v
 Neon / Supabase Postgres
        |
        +----------------------+
        |                      |
        v                      v
 training pipeline          FastAPI
        |                      |
        v                      v
    ML model              prediction
        |                      |
        v                      v
 Hugging Face Hub         prediction log
                               |
                               v
                         actual outcome
                               |
                               v
                           monitoring
```

Parquet is currently used as a practical Silver and Gold development format. The cloud-hosted Postgres database will become the central storage for features, predictions, and traceability in the course project.

---

## Required system components

The project is built around six required components.

### A. Feature pipeline

- fetches fresh data from Trafiklab
- validates missing values, duplicates, and unreasonable values
- transforms raw data into features
- writes features to Postgres
- runs on a schedule
- runs in a container

### B. Training pipeline

- reads features from Postgres
- retrains the model
- evaluates the model
- registers a new model version in Hugging Face Hub
- produces at least two registered model versions during the project

### C. Inference service

A FastAPI service with at least:

```text
/predict
/health
```

The service must:

- run in a container
- load a versioned model from Hugging Face Hub
- fetch current features
- return a prediction
- be available through a public HTTPS endpoint

Planned deployment is **Render**, unless another solution is agreed with the teacher.

### D. Traceability

Each prediction must be traceable to:

- data and timestamp
- git commit
- model version
- prediction timestamp

Predictions will therefore be logged in Postgres.

### E. Monitoring

When the actual outcome for a prediction becomes available, the system must:

- compare prediction and actual outcome
- calculate an error metric over time
- visualize model quality
- define a threshold for model degradation
- include at least one automatic data quality check

### F. CI/CD and code review

GitHub Actions will:

- run tests and linting on Pull Requests
- build the container image when changes are merged to `main`
- tag the container image with the git commit

All code merged into `main` goes through a Pull Request and review.

---

## Current status

Already working:

- WSL2 / Ubuntu development environment
- Git and shared GitHub repository
- Python environment with `uv`
- Docker Desktop with WSL2 integration
- Trafiklab Realtime API access
- realtime ingestion for Rågsved
- metro filtering
- timestamped Bronze/raw JSON snapshots
- ingestion metadata
- logging and basic error handling
- separate one-shot realtime fetch and collector
- Bronze -> Silver realtime transformation
- Silver data written to Parquet
- Trafiklab KoDa historical data access
- KoDa GTFS Static download and parsing
- KoDa TripUpdates download by date and hour
- automatic extraction of KoDa `.7z` archives
- GTFS-Realtime protobuf parsing
- automatic mapping of Rågsved and line 19 through GTFS Static data
- duplicate and conflicting-observation checks
- hourly historical Silver Parquet files
- multi-hour Gold training dataset generation
- prediction observation selection around five minutes before scheduled departure
- target generation from the final observed delay after scheduled departure
- `run_koda_day.py` orchestration for fetch -> extract -> transform -> Gold
- restart-safe skipping of already completed Silver partitions
- automatic cleanup of extracted protobuf files after successful transformation

---

## Near-term plan

Current priority order:

```text
1. Collect a full day of KoDa historical data
2. Expand historical coverage to multiple days
3. Train a simple loadable baseline model
4. Create Postgres in Neon or Supabase
5. Build the feature pipeline -> Postgres
6. Containerize and schedule the feature pipeline
7. Build the training pipeline -> Hugging Face Hub
8. Build FastAPI inference -> Render
9. Add prediction logging and full traceability
10. Add monitoring and actual-outcome comparison
11. Add CI/CD and automated tests
```

An important project milestone is to have **historical data and a loadable baseline model by September 4, 2026**.

---

## Project structure

Current structure is approximately:

```text
stockholm-transit-ml/
├── data/
│   ├── raw/
│   │   └── koda/
│   ├── silver/
│   │   └── koda/
│   └── gold/
│       └── training/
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
│   │   └── run_koda_day.py
│   ├── transformation/
│   │   ├── transform_realtime.py
│   │   ├── transform_koda.py
│   │   └── build_training_dataset.py
│   └── stockholm_transit_ml/
├── tests/
├── .env.example
├── .gitignore
├── pyproject.toml
├── uv.lock
└── README.md
```

The complete `data/` directory is ignored by Git. Raw archives, extracted protobuf files, Silver Parquet files, Gold datasets, virtual environments, and real API keys must not be committed to the repository.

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

`uv sync` creates or updates the project `.venv` based on `pyproject.toml` and `uv.lock`.

Create a local environment file:

```bash
cp .env.example .env
```

Then add your own Trafiklab API keys to `.env`.

For KoDa, the project expects:

```text
TRAFIKLAB_KODA_API_KEY=your_key_here
```

Do not commit the real `.env` file.

---

## Run ingestion

### Realtime ingestion

Fetch one realtime snapshot:

```bash
uv run python src/ingestion/fetch_realtime.py
```

Run the collector:

```bash
uv run python src/ingestion/run_realtime_collector.py
```

Run the current Bronze -> Silver transformation:

```bash
uv run python src/transformation/transform_realtime.py
```

### Historical KoDa ingestion

KoDa historical TripUpdates are processed as hourly partitions. Each hour follows this flow:

```text
fetch -> .7z archive -> extract -> protobuf -> transform -> Silver Parquet
```

Fetch one hour of historical TripUpdates:

```bash
uv run python src/ingestion/fetch_koda.py \
  --date 2026-08-20 \
  --hour 9
```

`--date` selects the service date and `--hour` selects one hour from `0` to `23`.

Extract the downloaded archive:

```bash
uv run python src/ingestion/extract_koda.py \
  --date 2026-08-20 \
  --hour 9
```

Transform the extracted protobuf snapshots into an hourly Silver Parquet file:

```bash
uv run python src/transformation/transform_koda.py \
  --date 2026-08-20 \
  --hour 9
```

The transformation uses GTFS Static data for the same date to identify line 19 trips and the correct Rågsved platform stop IDs.

Build the Gold training dataset from all available Silver files for one date:

```bash
uv run python src/transformation/build_training_dataset.py \
  --date 2026-08-20
```

The Gold builder reads all matching hourly Silver partitions for the date, concatenates them, checks for conflicting duplicate observations, removes repeated observations across hour boundaries, and creates one training row per eligible trip.

The current target definition is:

```text
Prediction observation: snapshot nearest five minutes before scheduled departure
Target: final observed delay after scheduled departure
Target time: first timestamp where that final delay value becomes known
```

### Run a KoDa day or hour range

The recommended way to process historical data is through the pipeline runner:

```bash
uv run python src/pipelines/run_koda_day.py \
  --date 2026-08-20 \
  --start-hour 0 \
  --end-hour 23
```

For a smaller test range:

```bash
uv run python src/pipelines/run_koda_day.py \
  --date 2026-08-20 \
  --start-hour 7 \
  --end-hour 13
```

The runner processes each hour sequentially:

```text
fetch
  -> extract
  -> transform
  -> verify Silver output
  -> remove extracted protobuf files
```

If a Silver file already exists for an hour, that hour is skipped. This makes the pipeline restart-safe and avoids downloading and transforming completed partitions again.

After the selected hour range is complete, the runner rebuilds the Gold training dataset from all available Silver files for that date.

GTFS Static data for the selected date must already be available before running the historical pipeline. It only needs to be downloaded once per service date/version and is reused across hourly transformations.

---

## Notebook environment

Jupyter and the project kernel are managed through the project's `uv` environment.

For example, start Jupyter Lab with:

```bash
uv run jupyter lab
```

In VS Code, use the project interpreter:

```text
.venv/bin/python
```

---

## Git workflow

`main` should remain stable.

New work is done on feature branches:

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

Then create a Pull Request against `main`.

The GitHub Project board should reflect the real project status using:

```text
Backlog
Todo
In progress
Done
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

## Data governance

The public transport data does not contain personal information.

The project will document:

- who owns the data
- Trafiklab's current usage and licensing terms
- whether the data may be stored and redistributed
- how stored project data will be handled after the course ends

Large raw datasets will not be published in the Git repository.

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
