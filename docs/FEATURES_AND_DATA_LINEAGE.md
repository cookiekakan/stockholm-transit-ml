# KoDa-pipeline: data, features och motiveringar

Det här dokumentet beskriver på en grundläggande nivå hur KoDa-datan går från rå historisk trafikdata till färdiga features för modellträning.

Syftet är att göra det lätt att förstå:

- vilken data vi får från KoDa
- hur datan bearbetas steg för steg
- vilka features som skapas
- varför varje feature finns
- vilka kolumner som **inte** ska användas som modellinput
- hur vi hanterar dubletter, saknade timmar och datakvalitet

Dokumentet beskriver den pipeline vi har byggt för **SL linje 19 vid Rågsved**.

---

## 1. Datakällor

Vi använder två typer av KoDa-data.

### KoDa GTFS-RT TripUpdates

För varje datum och timme hämtas ett separat arkiv.

Exempel:

```text
2026-08-20 hour 00
2026-08-20 hour 01
2026-08-20 hour 02
...
2026-08-20 hour 23
```

Varje timme hämtas som en `.7z`-fil.

Arkivet innehåller många protobuf-filer (`.pb`) med historiska snapshots av TripUpdates.

En snapshot beskriver hur trafikläget såg ut vid en viss tidpunkt.

Det betyder att samma resa kan förekomma många gånger under samma timme.

Exempel:

```text
08:40:00  trip A  delay 0
08:40:30  trip A  delay 10
08:41:00  trip A  delay 15
08:41:30  trip A  delay 15
```

Detta är inte automatiskt dubletter. Det är olika observationer av samma resa över tid.

### KoDa Static GTFS

För varje dag hämtas även Static GTFS.

Det innehåller bland annat:

```text
stops.txt
trips.txt
stop_times.txt
routes.txt
```

Static GTFS används för att förstå vad TripUpdates-datan betyder.

Exempel:

- vilket `trip_id` som hör till vilken resa
- vilka stopp resan passerar
- vilken plattform vid Rågsved resan använder
- vilken färdriktning resan har
- schemalagd avgångstid

---

## 2. Rådata / Bronze

Den råa KoDa-datan sparas under `data/raw/`.

Exempel:

```text
data/raw/koda/sl_tripupdates_2026-08-20_08.7z
```

Arkivet packas sedan upp temporärt till protobuf-filer.

Exempel:

```text
data/raw/koda/unpacked/2026-08-20_08/
```

De uppackade protobuf-filerna är endast ett mellanled i pipelinen och kan tas bort efter att timmen transformerats.

Syftet med att behålla `.7z`-arkivet är framför allt:

- reproducerbarhet under utveckling
- restart/recovery
- möjlighet att köra om transformationen utan att direkt behöva hämta samma arkiv igen

---

## 3. Varför KoDa körs timme för timme

Vi valde att hämta KoDa per timme i stället för att behandla ett helt dygn som en enda enhet.

Motiveringen är robusthet.

Om timme 13 misslyckas vill vi inte behöva börja om från timme 00.

Pipeline-logiken blir ungefär:

```text
00 -> klar
01 -> klar
02 -> klar
...
13 -> fel
```

När pipelinen körs igen kan färdiga Silver-filer hoppas över och arbetet fortsätta där data saknas.

Det gör pipelinen mer restart-safe.

---

## 4. Saknad timme är inte samma sak som tom timme

Det är viktigt att skilja på två situationer.

### Giltig tom timme

KoDa-arkivet kunde hämtas och läsas, men det fanns inga relevanta linje 19-observationer vid Rågsved.

Då är timmen giltig och en tom Silver-partition kan skapas.

```text
hour 02
data hämtad
0 relevanta observationer
-> giltig tom Silver
```

### Unavailable timme

KoDa kunde inte leverera arkivet, till exempel om API:t fortsätter svara HTTP 202 under lång tid.

```text
hour 01
KoDa svarar 202
arkivet blir aldrig tillgängligt
-> unavailable
```

En sådan timme ska **inte** behandlas som om den innehöll noll trafik.

Det är en datakvalitetsfråga: vi vet inte vad timmen innehöll.

---

## 5. Silver-data

`transform_koda.py` läser KoDa TripUpdates + Static GTFS och filtrerar ner datan till linje 19 vid Rågsved.

Rågsved har två KoDa-plattformar:

```text
9022001001711001
9022001001711002
```

Silver innehåller observationer över tid.

Viktiga kolumner är bland annat:

| Kolumn | Betydelse |
|---|---|
| `trip_id` | Identifierar en resa i KoDa/GTFS |
| `stop_id` | KoDa-ID för plattform/stopp vid Rågsved |
| observationstid | När denna historiska TripUpdate-observation gäller |
| `scheduled_departure` | Schemalagd avgångstid från Rågsved |
| `delay` | Försening i sekunder vid observationstillfället |

Silver är alltså fortfarande observationsdata.

En resa kan ha många Silver-rader eftersom vi observerar samma resa flera gånger.

---

## 6. Dubletter

KoDa-data kan innehålla exakt samma observation mer än en gång.

Vi skiljer på:

```text
samma resa vid olika timestamps
```

och

```text
samma resa + samma stopp + samma timestamp
```

Den första är giltig tidsserie-data.

Den andra är en faktisk observationsdublett.

### Dubletter inom en timme

Silver dedupliceras på ungefär:

```text
trip_id
+ stop_id
+ timestamp
```

Om exakt samma observation förekommer flera gånger behålls en rad.

Exempel:

```text
trip A | stop X | 08:41:00 | delay 15
trip A | stop X | 08:41:00 | delay 15
```

blir:

```text
trip A | stop X | 08:41:00 | delay 15
```

### Konflikter

En mycket viktig skillnad är om samma nyckel förekommer med olika värden.

Exempel:

```text
trip A | stop X | 08:41:00 | delay 15
trip A | stop X | 08:41:00 | delay 45
```

Det är inte en vanlig dublett.

Det är en konflikt eftersom samma observationstid säger två olika saker.

Pipeline-logiken kontrollerar därför att dubletter inte innehåller motstridiga värden.

Om en sådan konflikt hittas ska pipelinen stoppa i stället för att godtyckligt välja ett värde.

### Dubletter mellan timmar

En observation nära timgränsen kan förekomma i två KoDa-arkiv.

Exempel:

```text
hour 08 archive -> observation 08:59:58
hour 09 archive -> samma observation 08:59:58
```

Därför dedupliceras datan även när dagens Silver-partitioner kombineras till Gold.

Det gör att timgränser inte skapar dubbla träningsrader.

---

## 7. Gold: en träningsrad per resa

Silver innehåller många observationer av varje resa.

Gold gör om detta till ett supervised learning-dataset.

Målet är ungefär:

> Givet vad vi vet cirka fem minuter före schemalagd avgång från Rågsved, vilken slutlig försening får tåget?

Varje kvalificerad resa blir därför ungefär en träningsrad.

---

## 8. Prediction window

Vi använder för närvarande ett prediction-fönster runt fem minuter före schemalagd avgång.

```text
4.5 <= minutes_to_departure <= 5.5
```

Motiveringen är att samma prediction-horizon ska användas både i historisk träning och vid live inference.

Fem minuter är inte tänkt som en universellt optimal tidpunkt.

Det är ett tydligt första scenario som gör det möjligt att:

- skapa konsekvent träningsdata
- jämföra samma tidpunkt mellan historik och live
- undvika training-serving skew
- senare jämföra med exempelvis 10 eller 15 minuter före avgång

Om en resa saknar observation inom prediction-fönstret skapas ingen träningsrad för den resan.

---

## 9. Gold-kolumner

Vårt historiska training dataset innehåller bland annat:

```text
trip_id
stop_id
prediction_time
scheduled_departure
minutes_to_departure
current_delay
target_time
final_delay
target_minutes_after_departure
service_date
```

Nedan beskrivs varje kolumn.

### `trip_id`

**Ursprung:** GTFS/TripUpdates.

**Betydelse:** Identifierar den specifika resan i källdatan.

**Varför den finns:** Behövs för deduplicering, spårbarhet, gruppering av observationer till samma resa och koppling mellan TripUpdates och Static GTFS.

**Modellfeature?** Nej. `trip_id` är främst en identifierare och ska inte användas som generell ML-signal.

### `stop_id`

**Ursprung:** KoDa GTFS.

Rågsved-plattformarna är:

```text
9022001001711001
9022001001711002
```

**Betydelse:** Identifierar vilken plattform/stoppvariant observationen gäller.

**Varför den finns:** Behövs för filtrering till Rågsved, deduplicering, identifiering av färdriktning i KoDa och spårbarhet tillbaka till källdatan.

**Modellfeature?** Inte direkt. KoDa och Trafiklab Realtime använder olika stop-ID-system. Därför vill vi inte att modellen ska lära sig råa `stop_id`. I stället skapar vi en gemensam feature: `travel_direction`.

### `prediction_time`

**Ursprung:** Historiskt är detta observationstiden för den KoDa-snapshot som valts nära fem minuter före avgång. Live motsvarar den Trafiklab Realtimes `source_timestamp`.

**Betydelse:** Den tidpunkt då den information som används för predictionen gäller.

Exempel:

```text
prediction_time       08:47:03
scheduled_departure   08:52:00
```

Det betyder att modellen får använda information som var känd cirka 08:47.

**Varför den finns:** Behövs för beräkning av `minutes_to_departure`, temporal spårbarhet och kontroll att historisk och live data representerar samma prediction-tidpunkt.

**Modellfeature?** Inte som rå timestamp i nuvarande feature-set. Den används för att skapa andra features och för lineage/spårbarhet.

### `scheduled_departure`

**Ursprung:** GTFS Static / schemat.

**Betydelse:** Schemalagd avgångstid från Rågsved.

**Varför den finns:** Behövs för att beräkna hur långt före avgång observationen ligger, skapa tidsfeatures och bestämma lokal trafikdag.

**Tidszon:** Canonical representation lagras som timezone-aware UTC. När kalenderfeatures skapas konverteras tiden till `Europe/Stockholm`.

**Modellfeature?** Inte som rå timestamp. Den används för att skapa exempelvis `scheduled_hour` och `weekday`.

### `minutes_to_departure`

**Skapad feature:** Ja.

**Beräkning:**

```text
scheduled_departure - prediction_time
```

omvandlat till minuter.

Exempel:

```text
scheduled_departure = 08:52:00
prediction_time     = 08:47:00
minutes_to_departure = 5.0
```

**Varför den finns:** Modellen behöver veta hur nära avgång observationen togs. En försening observerad 5 minuter före avgång har inte exakt samma betydelse som en observation 15 minuter före avgång.

**Modellfeature?** Ja.

**Datatyp:** `float64`.

### `current_delay`

**Ursprung:** KoDa TripUpdates `delay`. I Trafiklab Realtime motsvaras den av `delay`.

**Betydelse:** Den försening som är känd vid `prediction_time`. Enheten är sekunder.

Exempel:

```text
current_delay = 65
```

betyder 65 sekunders försening vid observationstidpunkten.

**Varför den finns:** Detta är den viktigaste direkta realtidssignalen. Om tåget redan är 60 sekunder sent fem minuter före avgång är det relevant information för att förutsäga den slutliga förseningen.

**Modellfeature?** Ja.

**Datatyp:** Standardiseras till `float64` både för KoDa och Realtime.

### `service_date`

**Ursprung:** Historiskt från Gold/KoDa. För Realtime härleds den från schemalagd avgång i svensk lokal tid.

**Betydelse:** Vilken lokal trafikdag resan tillhör.

**Varför den finns:** Behövs för partitionslogik, train/validation/test-split över tid, spårbarhet, datakvalitet och för att undvika problem om `trip_id` återanvänds mellan dagar.

**Modellfeature?** Nej, inte direkt.

---

## 10. Targets / facit

Dessa kolumner finns endast i historisk KoDa-data.

De är inte tillgängliga när en live prediction görs.

### `final_delay`

**Ursprung:** Skapas från de historiska observationerna efter den schemalagda avgångstiden.

**Betydelse:** Den slutliga observerade förseningen som används som modellens facit. Enheten är sekunder.

**Varför den finns:** Det är modellens target:

```text
y = final_delay
```

**Modellfeature?** Nej. Det är det modellen försöker förutsäga.

### `target_time`

**Skapad metadata:** Ja.

**Betydelse:** Den första historiska timestamp där det värde som används som `final_delay` har blivit känt i KoDa-observationerna.

Det betyder **inte nödvändigtvis exakt när tåget fysiskt anlände eller avgick från perrongen**.

Det beskriver när vårt historiska facit blev observerbart i datan.

**Varför den finns:** Behövs för att förstå hur facit skapats, kontrollera target-kvalitet, senare monitoring och spårbarhet.

**Modellfeature?** Nej. `target_time` ligger i framtiden relativt `prediction_time`. Att använda den som input skulle vara data leakage.

### `target_minutes_after_departure`

**Skapad metadata:** Ja.

**Beräkning:** Ungefär `target_time - scheduled_departure`, i minuter.

**Betydelse:** Hur långt efter schemalagd avgång vårt slutliga facit blev observerbart.

**Varför den finns:** Används för datakvalitetskontroll, analys av hur target skapas och monitoring.

**Modellfeature?** Nej. Den är framtidsinformation.

---

## 11. Gemensam feature engineering för KoDa och Realtime

För att undvika training-serving skew använder vi samma featurekod för historisk träning och live prediction.

```text
KoDa Gold
    ↓
build_koda_features()
    ↓
add_model_features()

Realtime Silver
    ↓
build_realtime_features()
    ↓
add_model_features()
```

Målet är att modellen ska få exakt samma typer av features oavsett datakälla.

---

## 12. `travel_direction`

**Skapad feature:** Ja.

### Problemet den löser

KoDa och Realtime uttrycker riktning på olika sätt.

KoDa har två olika plattforms-ID:n vid Rågsved.

Vi verifierade via GTFS `stop_times.txt` vilket nästa stopp är.

Resultatet blev:

```text
KoDa stop_id 9022001001711001
direction_id 1
nästa stopp Högdalen
-> towards_city
```

och:

```text
KoDa stop_id 9022001001711002
direction_id 0
nästa stopp Hagsätra
-> towards_hagsatra
```

Realtime har i stället destination/headsign, exempelvis:

```text
Hagsätra
Hässelby strand
Vällingby
Åkeshov
Alvik
```

Dessa mappas till samma canonical riktning:

```text
Hagsätra        -> towards_hagsatra

Hässelby strand -> towards_city
Vällingby       -> towards_city
Åkeshov         -> towards_city
Alvik           -> towards_city
```

**Varför den finns:** Förseningens beteende kan skilja sig beroende på färdriktning. Dessutom ger den oss en feature som betyder samma sak i KoDa och Realtime.

**Modellfeature?** Den semantiska textkolumnen används främst för begriplighet och spårbarhet. För modeller som kräver numerisk input skapar vi `travel_direction_code`.

---

## 13. `travel_direction_code`

**Skapad feature:** Ja.

Mapping:

```text
towards_hagsatra = 0
towards_city     = 1
```

**Varför den finns:** Random Forest och flera andra modeller arbetar enklast med numeriska features. Vi använder inte rå `stop_id`, eftersom source-ID:n skiljer sig mellan KoDa och Realtime.

**Modellfeature?** Ja.

**Datatyp:** `int64`.

---

## 14. `scheduled_hour`

**Skapad feature:** Ja.

**Ursprung:** Skapas från `scheduled_departure`. Först konverteras timestampen till `Europe/Stockholm`, sedan hämtas timmen.

Exempel:

```text
scheduled_departure UTC = 14:30
Europe/Stockholm        = 16:30
scheduled_hour          = 16
```

**Varför den finns:** Trafikmönster kan skilja sig beroende på tid på dagen, exempelvis rusningstid, mitt på dagen och kväll.

**Modellfeature?** Ja.

**Datatyp:** `int64`.

---

## 15. `weekday`

**Skapad feature:** Ja.

**Ursprung:** Skapas från schemalagd avgång i `Europe/Stockholm`.

Pandas använder:

```text
Monday = 0
Tuesday = 1
...
Sunday = 6
```

**Varför den finns:** Trafikmönster kan skilja sig mellan olika veckodagar.

**Modellfeature?** Ja.

**Datatyp:** `int64`.

---

## 16. `is_weekend`

**Skapad feature:** Ja.

**Beräkning:**

```text
weekday >= 5
```

Det betyder:

```text
Saturday -> 1
Sunday   -> 1
övriga   -> 0
```

**Varför den finns:** Helgtrafik kan bete sig annorlunda än vardagstrafik. Det är en enklare signal än att modellen själv måste dra slutsatsen från `weekday`.

**Modellfeature?** Ja.

**Datatyp:** `int64`.

---

## 17. Nuvarande modellfeatures

Det gemensamma feature-kontraktet är för närvarande:

```text
current_delay
minutes_to_departure
scheduled_hour
weekday
is_weekend
travel_direction_code
```

Datatyperna standardiseras till:

```text
current_delay            float64
minutes_to_departure     float64
scheduled_hour             int64
weekday                    int64
is_weekend                 int64
travel_direction_code      int64
```

Samma kontrakt används för KoDa och Realtime.

Det är viktigt för att undvika att träningen och live-systemet behandlar samma information på olika sätt.

---

## 18. Kolumner som inte ska användas som modellfeatures

Följande kolumner är viktiga men ska inte skickas direkt till modellen:

```text
trip_id
stop_id
prediction_time
scheduled_departure
service_date
target_time
target_minutes_after_departure
final_delay
```

### Identifierare / metadata

```text
trip_id
stop_id
service_date
prediction_time
scheduled_departure
```

används för spårbarhet, joins och feature engineering.

### Framtida information / facit

```text
target_time
target_minutes_after_departure
final_delay
```

är information som inte finns vid prediction-tillfället.

`final_delay` är target `y`.

De andra target-relaterade kolumnerna är metadata för facit och monitoring.

---

## 19. Data leakage

En feature får bara innehålla information som hade varit tillgänglig vid `prediction_time`.

Exempel på tillåten information:

```text
current_delay
minutes_to_departure
scheduled_hour
weekday
travel_direction
```

Exempel på otillåten information:

```text
final_delay
target_time
target_minutes_after_departure
```

Om framtidsinformation används under träning kan modellen se mycket bättre ut i test än den faktiskt fungerar live.

---

## 20. Validering före lagring/modell

Canonical features valideras innan de går vidare i produktionsflödet.

Vi kontrollerar bland annat:

- required columns finns
- datasetet inte är oväntat tomt
- kritiska värden inte är null
- numeriska kolumner innehåller giltiga numeriska värden
- `travel_direction` endast innehåller godkända canonical values
- exakt samma observation inte förekommer flera gånger

Dublettnyckeln för observationer bygger på:

```text
trip_id
+ stop_id
+ prediction_time
```

---

## 21. Varför vi inte filtrerar bort stora förseningar

Historisk KoDa-data innehåller ibland stora positiva eller negativa delays.

Vi har valt att inte automatiskt kasta bort en observation bara för att förseningen är stor.

Motiveringen är att stora förseningar kan vara verklig trafikdata.

En outlier ska inte automatiskt betraktas som fel.

I stället kontrollerar vi datans struktur, dubletter och konflikter.

---

## 22. Multi-day training corpus

Varje dag bygger först ett eget Gold-dataset.

Därefter kombineras flera dagar till ett training corpus.

Exempel:

```text
2026-08-17 Gold
2026-08-18 Gold
2026-08-19 Gold
...
2026-08-23 Gold
       ↓
multi-day training corpus
```

`service_date` behålls så att varje rad fortfarande går att koppla till sin dag.

Det gör att vi senare kan göra tidsbaserad train/validation/test-split i stället för att blanda framtida och tidigare dagar slumpmässigt.

---

## 23. PostgreSQL / Neon

Gold/Parquet används som ett mellanlager.

Produktionsflödet är tänkt som:

```text
KoDa
↓
Raw
↓
Silver Parquet
↓
Gold Parquet
↓
build_koda_features()
↓
validate_features()
↓
add_model_features()
↓
Neon PostgreSQL
```

Neon lagrar alltså den färdiga, användbara datan.

Råa `.7z`, `.zip`, protobuf-filer och Silver behöver inte lagras i PostgreSQL.

---

## 24. `feature_id`

I PostgreSQL får varje historisk feature-rad ett eget `feature_id`.

Exempel:

```text
feature_id BIGSERIAL PRIMARY KEY
```

**Varför den finns:** Den används för lineage/spårbarhet.

När en prediction senare görs ska vi kunna koppla:

```text
prediction
-> exakt feature-rad
-> exakt modellversion
-> exakt kodversion
```

`feature_id` är **inte en modellfeature**. Det är en teknisk identifierare.

---

## 25. Naturlig unikhet i PostgreSQL

För historiska features använder vi även en naturlig unikhetsregel ungefär:

```text
service_date
+ trip_id
+ stop_id
+ prediction_time
```

Det gör skrivningen idempotent.

Om samma GitHub Actions-jobb körs igen ska samma observation inte skapas som en ny dublett.

---

## 26. Sammanfattning av feature-flödet

```text
KoDa GTFS-RT hourly archives
        ↓
protobuf snapshots
        ↓
filter: line 19 + Rågsved
        ↓
deduplicate observations
        ↓
Silver hourly Parquet
        ↓
combine hourly partitions
        ↓
remove cross-hour duplicates
        ↓
select observation ~5 min before departure
        ↓
derive target/final delay
        ↓
Daily Gold
        ↓
Multi-day corpus
        ↓
build_koda_features()
        ↓
travel_direction
        ↓
add_model_features()
        ↓
current_delay
minutes_to_departure
scheduled_hour
weekday
is_weekend
travel_direction_code
        ↓
validate
        ↓
Neon PostgreSQL
        ↓
model training
```

---

## 27. Kort feature-tabell

| Kolumn | Skapad? | Modellfeature? | Motivation |
|---|---:|---:|---|
| `trip_id` | Nej | Nej | Identifiera och spåra resa |
| `stop_id` | Nej | Nej | Plattform/stopp, dedupe och riktning |
| `prediction_time` | Väljs från observation | Nej | Tidpunkt då modellinformationen var känd |
| `scheduled_departure` | Nej | Nej | Schema, tidsberäkningar och kalenderfeatures |
| `minutes_to_departure` | Ja | Ja | Hur långt före avgång observationen gjordes |
| `current_delay` | Nej/normaliseras | Ja | Försening som är känd vid prediction |
| `service_date` | Delvis härledd | Nej | Trafikdag, partition och temporal split |
| `travel_direction` | Ja | Nej direkt | Gemensam riktning mellan KoDa och Realtime |
| `travel_direction_code` | Ja | Ja | Numerisk representation av riktningen |
| `scheduled_hour` | Ja | Ja | Trafikmönster beroende på tid på dagen |
| `weekday` | Ja | Ja | Trafikmönster beroende på veckodag |
| `is_weekend` | Ja | Ja | Enkel vardag/helg-signal |
| `final_delay` | Ja/target | Nej, target | Det modellen försöker förutsäga |
| `target_time` | Ja | Nej | När historiskt facit först blev känt |
| `target_minutes_after_departure` | Ja | Nej | DQ/monitoring av hur facit skapades |
| `feature_id` | Ja i DB | Nej | Teknisk lineage/spårbarhet |

---

## 28. Grundprinciper

De viktigaste designvalen i pipelinen är:

1. **Historisk och live data ska få samma feature-betydelse.**
2. **Future/target-information får aldrig användas som modellinput.**
3. **Dubletter tas bort, men konflikter ska inte döljas.**
4. **Saknad källdata ska inte låtsas vara tom trafik.**
5. **Timestamps lagras konsekvent som UTC.**
6. **Kalenderfeatures skapas i Europe/Stockholm.**
7. **Source-specifika IDs används för lineage, inte som generell ML-signal.**
8. **Feature engineering ska ske i gemensam kod för träning och inference.**
9. **PostgreSQL-skrivningar ska vara idempotenta.**
10. **Varje prediction ska senare kunna spåras tillbaka till exakt input, modellversion och kodversion.**
