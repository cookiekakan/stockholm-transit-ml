# Stockholm Transit ML

A Data Engineering / MLOps learning project using Stockholm public transport data.

## Goal

Build an end-to-end pipeline that collects realtime public transport data,
creates a historical dataset and eventually trains and deploys a model for
predicting delays.

## Current architecture

Trafiklab Realtime API
→ Raw/Bronze JSON snapshots
→ Transformation
→ Silver dataset
→ Features
→ ML model
→ FastAPI
→ Docker
→ Orchestration / monitoring

## Current status

Implemented:

- Realtime data ingestion for Rågsved
- Timestamped raw JSON snapshots
- Logging and basic error handling
- Realtime collector
- Initial Bronze → Silver transformation
- Metro filtering

Currently working on:

- Automatically selecting the latest raw snapshot
- Silver storage
- Parquet

## Setup

Clone the repository:

```bash
git clone https://github.com/cookiekakan/stockholm-transit-ml.git
cd stockholm-transit-ml

# Install dependencies:
uv sync

# Create your local enviroment file:
cp .env.example .env
# and add your API keys to .env

# Run one realtime fetch:
uv run python src/ingestion/fetch_realtime.py

# Run the realtime collector:
uv run python src/ingestion/run_realtime_collector.py

# Run the current transformation:
uv run python src/transformation/transform_realtime.py
```

## Data

Raw API data is stored locally under:
```text
data/raw/
```
Raw data and API keys are intentionally excluded from Git.

## Team workflow

Development should happen on feature branches and be merged into main
through pull requests.