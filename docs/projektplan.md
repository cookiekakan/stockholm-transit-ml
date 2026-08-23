# Stockholm Transit ML -- projektplan från rådata till produktionspipeline

## Syfte

Det här är ett sidoprojekt parallellt med kursen
**Data-engineering-AI25**. Målet är att bygga hela kedjan efter och runt
en maskininlärningsmodell -- inte bara träna en modell i en notebook.

Projektidén är att samla in kollektivtrafikdata för Stockholm, bygga
historik över bland annat förseningar och därefter utveckla en
ML-lösning som kan användas genom en riktig produktionslik pipeline.

Projektet är medvetet uppdelat i små steg så att nya Data Engineering-,
Linux-, Docker- och produktionskoncept lärs in längs vägen.

------------------------------------------------------------------------

# Översikt

``` text
Datakällor
   ↓
Ingestion
   ↓
Raw / Bronze
   ↓
Transformation
   ↓
Silver
   ↓
Feature engineering
   ↓
ML-träning
   ↓
Modellartefakt
   ↓
API / FastAPI
   ↓
Docker
   ↓
Orkestrering
   ↓
Monitoring / tester
```

Projektet börjar lokalt och byggs successivt mot ett mer produktionslikt
system.

------------------------------------------------------------------------

# Fas 0 -- utvecklingsmiljö

## Mål

Skapa en Linux-baserad utvecklingsmiljö som liknar hur Data Engineering-
och ML-system ofta körs i produktion.

## Upplägg

-   Windows som värdsystem
-   WSL2
-   Ubuntu som huvudsaklig utvecklingsterminal
-   VS Code kopplat till WSL
-   Git för versionshantering
-   `uv` för Pythonmiljö och dependencies
-   Docker Desktop i Windows med WSL2-backend
-   Projekt lagras i Linux-filsystemet, exempelvis:

``` text
~/projects/stockholm-transit-ml
```

och inte under `/mnt/c/...`.

## Projektstruktur

Ungefär:

``` text
stockholm-transit-ml/
├── data/
│   ├── raw/
│   └── processed/
├── notebooks/
├── src/
│   ├── ingestion/
│   ├── transformation/
│   └── stockholm_transit_ml/
├── tests/
├── .env
├── .gitignore
├── pyproject.toml
├── uv.lock
└── README.md
```

## Viktiga principer

`.env` används för hemligheter som API-nycklar och ska inte committas.

`data/raw/` ska normalt inte versionshanteras eftersom datamängden kan
växa snabbt.

Git används lokalt även innan GitHub kopplas in:

``` text
filer → git add → git commit → lokal historik
                              ↓
                         git push
                              ↓
                           GitHub
```

### Status

**✅ KLAR**

------------------------------------------------------------------------

# Fas 1 -- Data ingestion

## 1.1 Första API-hämtningen

Första övningen använder SL:s Transport API för att hämta
hållplatsinformation.

Exempel på endpoint:

``` text
https://transport.integration.sl.se/v1/sites?expand=true
```

Script:

``` text
src/ingestion/fetch_sites.py
```

Syftet är framför allt att lära sig:

-   `requests`
-   HTTP GET
-   `response`
-   `response.raise_for_status()`
-   JSON/text
-   `pathlib.Path`
-   skriva filer från Python
-   `if __name__ == "__main__":`

Data sparas tidsstämplat istället för att samma fil skrivs över.

Exempel:

``` text
data/raw/sites/
├── sites_20260813_134501.json
└── sites_20260813_134509.json
```

### Status

**✅ KLAR**

------------------------------------------------------------------------

## 1.2 Git och rådata

Projektet versionshanteras med Git.

Exempel:

``` bash
git status
git add .
git commit -m "Add initial SL data ingestion"
```

`.gitignore` ska bland annat skydda:

``` text
.env
.venv/
__pycache__/
*.pyc
data/raw/
```

Princip:

> Git versionshanterar kod och konfiguration. Rådata och hemligheter
> hålls utanför repot.

### Status

**✅ KLAR**

------------------------------------------------------------------------

## 1.3 Realtime-data

Nästa datakälla är **Trafiklab Realtime APIs**.

Det är viktigt att skilja detta från GTFS Sweden 3.

Projektet kan senare använda GTFS Sweden 3 static + realtime för en mer
standardiserad pipeline, men Trafiklab Realtime API används först
eftersom JSON-formatet gör det enklare att förstå och utveckla
ingestionen.

Första station:

**Rågsved**

Stop lookup används för att hitta rätt stopp/area och
realtime-endpointen används därefter för avgångar.

Rågsved innehåller både:

``` text
9851  → METRO
10170 → BUS
```

Realtime-svaret innehåller bland annat:

``` text
scheduled
realtime
delay
canceled
route
trip
agency
stop
platform
alerts
is_realtime
```

Tunnelbaneavgångar filtreras med:

``` python
if departure["route"]["transport_mode"] == "METRO":
```

Exempel på användbara fält:

``` text
trip_id
stop_id
scheduled
realtime
delay
direction
line
canceled
```

### Status

**✅ KLAR**

------------------------------------------------------------------------

## 1.4 Raw/Bronze snapshots

Istället för att bara spara filtrerad tunnelbanedata sparas hela
API-svaret i raw-lagret.

Det gör raw-data så nära källan som möjligt.

Varje ingestion får även metadata:

``` json
{
  "ingested_at": "2026-08-19T18:00:10",
  "source": "trafiklab_realtime",
  "area_id": "...",
  "data": {}
}
```

Skillnaden mellan tidsstämplarna:

-   API:ets timestamp beskriver källans data.
-   `ingested_at` beskriver när vår pipeline hämtade datan.

ISO 8601 används för vår timestamp.

### Status

**✅ KLAR**

------------------------------------------------------------------------

## 1.5 Upprepad datainsamling

Första enkla scheduleringen byggdes med:

``` python
while True:
    main()
    time.sleep(60)
```

Detta gjorde att snapshots kunde samlas automatiskt.

Felhantering introducerades med `try/except`, så att ett tillfälligt
API-fel inte måste döda hela insamlingen.

Logging introducerades också:

``` python
logging
logger.info(...)
logger.exception(...)
```

Principen är:

``` text
fetch
 ↓
success → log + save
 ↓
wait
 ↓
fetch igen

error → log error → wait → försök igen
```

### Status

**✅ KLAR**

------------------------------------------------------------------------

## 1.6 Separera ingestion från scheduling

`fetch_realtime.py` ska endast veta **hur data hämtas**.

``` text
fetch_realtime.py
       ↓
     main()
       ↓
hämta en snapshot
```

Ett separat script:

``` text
run_realtime_collector.py
```

ansvarar tillfälligt för:

``` text
kör → vänta → kör → vänta
```

Det förbereder projektet för att senare ersätta den enkla schedulern med
exempelvis Airflow.

Princip:

> Separera "vad ska göras?" från "när ska det göras?"

### Status

**✅ KLAR**

------------------------------------------------------------------------

# Fas 2 -- Bronze → Silver transformation

## 2.1 Första transformationen

Fil:

``` text
src/transformation/transform_realtime.py
```

Den:

1.  läser en raw JSON-snapshot,
2.  hämtar `data["departures"]`,
3.  filtrerar `METRO`,
4.  skapar en enklare tabulär representation.

Exempel:

``` python
{
    "trip_id": "...",
    "stop_id": "9851",
    "scheduled": "...",
    "realtime": "...",
    "delay": 35,
    "direction": "Hagsätra",
    "line": "19",
    "canceled": False
}
```

Detta är början på Silver-lagret.

### Status

**✅ KLAR**

------------------------------------------------------------------------

## 2.2 Läs senaste raw-filen automatiskt

Istället för att hårdkoda:

``` python
RAW_FILE = Path("data/raw/realtime/någon_fil.json")
```

ska transformeringen automatiskt hitta senaste snapshoten.

Planerad lösning:

``` python
raw_files = list(RAW_DIR.glob("*.json"))
latest_file = max(raw_files, key=lambda path: path.stat().st_mtime)
```

Därefter läses `latest_file`.

### Status

**🟡 HÄR ÄR PROJEKTET NU**

Detta är nästa konkreta implementation.

------------------------------------------------------------------------

# Fas 3 -- Silver-lagring

När transformationen automatiskt kan läsa raw-data ska resultatet börja
sparas.

Första målet är att jämföra:

``` text
CSV
vs
Parquet
```

Projektet går sedan vidare med **Parquet** eftersom formatet är vanligt
i Data Engineering och lämpar sig väl för analytiska/tabulära dataset.

Planerad struktur:

``` text
data/
├── raw/
│   └── realtime/
└── processed/
    └── realtime/
```

Vi ska bland annat lära oss:

-   kolumnorienterad lagring
-   datatyper
-   komprimering
-   schema
-   partitions
-   varför Parquet ofta är bättre än CSV i pipelines

### Status

**⬜ EJ PÅBÖRJAD**

------------------------------------------------------------------------

# Fas 4 -- Bygg historiskt dataset

När Bronze → Silver fungerar för en fil ska transformationen kunna
bearbeta många snapshots.

Mål:

``` text
snapshot 1 ┐
snapshot 2 ├─→ transformation → historiskt dataset
snapshot 3 ┤
snapshot N ┘
```

Problem som måste lösas:

-   dubletter
-   samma `trip_id` observeras flera gånger
-   ingestion timestamps
-   förändring av delay över tid
-   canceled trips
-   saknade värden
-   schema validation

Det här är där projektet börjar bli ett riktigt
tidsserie-/observationsdataset.

### Status

**⬜ EJ PÅBÖRJAD**

------------------------------------------------------------------------

# Fas 5 -- Datakvalitet och tester

Vi ska lägga till automatiska kontroller.

Exempel:

``` text
delay ska vara numeriskt
scheduled ska kunna tolkas som datetime
trip_id ska finnas
transport_mode ska vara förväntat värde
```

Tester placeras under:

``` text
tests/
```

Vi introducerar bland annat:

-   `pytest`
-   unit tests
-   datavalidering
-   felaktiga API-svar
-   tomma datasets
-   schemaförändringar

Målet är att pipelinefel ska upptäckas automatiskt.

### Status

**⬜ EJ PÅBÖRJAD**

------------------------------------------------------------------------

# Fas 6 -- Feature engineering

Silver-datan omvandlas till features för ML.

Möjliga features:

``` text
tid på dagen
veckodag
station
riktning
linje
tidigare observerad delay
rusningstid
trip-information
historiska förseningar
```

Senare kan externa datakällor läggas till, exempelvis väder, om det
faktiskt förbättrar problemet.

Viktigt:

> Feature engineering ska vara reproducerbar kod i pipelinen, inte
> manuella notebook-steg.

Notebooks får fortfarande användas för exploration.

### Status

**⬜ EJ PÅBÖRJAD**

------------------------------------------------------------------------

# Fas 7 -- Modellträning

När datasetet är stabilt tränas en modell.

Målet är inte främst att hitta världens bästa ML-modell utan att bygga
en reproducerbar träningspipeline.

Exempel:

``` text
Silver data
   ↓
features
   ↓
train/validation/test
   ↓
model training
   ↓
evaluation
   ↓
model artifact
```

Möjligt ML-problem:

> Prediktera framtida försening eller sannolikheten att en avgång blir
> försenad.

Vi börjar med enkla baselines innan mer avancerade modeller.

### Status

**⬜ EJ PÅBÖRJAD**

------------------------------------------------------------------------

# Fas 8 -- Modellartefakter och reproducerbarhet

Den färdigtränade modellen ska sparas som en artefakt istället för att
bara existera i notebook-minnet.

Vi ska hålla reda på exempelvis:

``` text
modellversion
träningsdatum
features
dataset/version
metrics
parametrar
```

Senare kan ett experiment-/model registry introduceras om det passar
kursen.

### Status

**⬜ EJ PÅBÖRJAD**

------------------------------------------------------------------------

# Fas 9 -- FastAPI

Den tränade modellen exponeras genom ett API.

Exempel:

``` text
Client
  ↓
HTTP request
  ↓
FastAPI
  ↓
modell
  ↓
prediction
  ↓
JSON response
```

Exempel på framtida endpoint:

``` text
POST /predict
```

Input kan innehålla information om avgång/station/tid och output en
predikterad försening.

Här lär vi oss bland annat:

-   REST
-   request/response
-   JSON schemas
-   validering
-   API-design
-   health endpoints

### Status

**⬜ EJ PÅBÖRJAD**

------------------------------------------------------------------------

# Fas 10 -- Docker

API:t och modellen paketeras i en Docker-image.

``` text
kod
+ dependencies
+ modell
+ runtime
      ↓
Docker image
      ↓
container
```

Vi ska förstå:

-   Dockerfile
-   image vs container
-   build context
-   portar
-   environment variables
-   volumes
-   reproducibla miljöer

Docker används redan i kursmiljön, men här appliceras det på det egna
ML-systemet.

### Status

**⬜ EJ PÅBÖRJAD**

------------------------------------------------------------------------

# Fas 11 -- Orkestrering

Den enkla:

``` python
while True:
    ...
```

är bara ett pedagogiskt första steg.

Senare ska en riktig orchestrator, sannolikt **Apache Airflow** om det
passar kursens progression, kunna styra pipeline-stegen.

Exempel:

``` text
fetch_raw
    ↓
validate_raw
    ↓
transform_silver
    ↓
build_features
    ↓
train/evaluate
```

Här introduceras:

-   DAG
-   tasks
-   dependencies
-   scheduling
-   retries
-   logs
-   failed runs
-   backfills

### Status

**⬜ EJ PÅBÖRJAD**

------------------------------------------------------------------------

# Fas 12 -- Databas / analytiskt lager

När filbaserad lagring är förstådd kan delar av datan flyttas till en
databas eller analytisk motor.

Målet är att kunna ställa frågor som:

``` sql
SELECT ...
FROM departures
WHERE ...
```

och analysera exempelvis:

-   genomsnittlig försening per station
-   försening per timme
-   linjer/riktningar med störst avvikelser
-   utveckling över tid

Exakt teknologi väljs när vi kommit hit så att den matchar kursen.

### Status

**⬜ EJ PÅBÖRJAD**

------------------------------------------------------------------------

# Fas 13 -- Monitoring

En produktionspipeline måste kunna svara på:

``` text
Kör systemet?
Kommer ny data in?
Har API:t börjat fela?
Har datans schema förändrats?
Har modellen blivit sämre?
```

Vi bygger successivt:

-   strukturerad logging
-   health checks
-   pipeline metrics
-   datakvalitetskontroller
-   felhantering
-   eventuell modell-/data-drift monitoring

### Status

**⬜ EJ PÅBÖRJAD**

------------------------------------------------------------------------

# Fas 14 -- CI/CD

När projektet blivit stabilt kopplas Git-repot till en CI/CD-process.

Exempel:

``` text
git push
   ↓
CI
   ├── lint
   ├── tests
   ├── data/schema tests
   └── Docker build
```

Målet är att kodändringar automatiskt verifieras innan de används.

GitHub Actions är en möjlig lösning.

### Status

**⬜ EJ PÅBÖRJAD**

------------------------------------------------------------------------

# Fas 15 -- Slutlig produktionslik arkitektur

Slutmålet är ungefär:

``` text
        DATA SOURCES
             │
             ▼
         INGESTION
             │
             ▼
      RAW / BRONZE DATA
             │
             ▼
       TRANSFORMATION
             │
             ▼
        SILVER DATA
             │
             ▼
      FEATURE PIPELINE
             │
             ▼
       MODEL TRAINING
             │
             ▼
       MODEL ARTIFACT
             │
             ▼
          FASTAPI
             │
             ▼
           DOCKER
```

med stöd runt omkring:

``` text
Git / GitHub
Testing
Logging
Airflow/orchestration
Monitoring
CI/CD
Configuration & secrets
```

Det centrala lärandemålet är alltså inte bara:

> "Kan modellen prediktera förseningar?"

utan:

> **"Kan vi bygga ett reproducerbart system som kontinuerligt hämtar
> data, transformerar den, tränar/versionerar en modell och gör modellen
> användbar i en produktionslik miljö?"**

------------------------------------------------------------------------

# Nuvarande position

``` text
Fas 0  Miljö                     ✅
Fas 1  Ingestion                 ✅
Fas 2  Första transformation     ✅
              │
              ▼
        ★ VI ÄR HÄR ★
  Automatisk latest-file lookup
              │
              ▼
Fas 3  Parquet / Silver          ⬜
Fas 4  Historiskt dataset        ⬜
Fas 5  Tester / datakvalitet     ⬜
Fas 6  Feature engineering       ⬜
Fas 7  ML training               ⬜
Fas 8  Model artifacts           ⬜
Fas 9  FastAPI                   ⬜
Fas 10 Docker                    ⬜
Fas 11 Orchestration             ⬜
Fas 12 Databas/analytics         ⬜
Fas 13 Monitoring                ⬜
Fas 14 CI/CD                     ⬜
Fas 15 Produktionslik helhet     ⬜
```

## Nästa konkreta steg

Implementera automatisk identifiering av senaste raw-snapshoten i:

``` text
src/transformation/transform_realtime.py
```

och därefter börja skriva den transformerade Silver-datan till Parquet.
