# Technical Document — Thrumsense

## 1. Architecture overview

A **single Python codebase**, two processes, two data stores. Deliberately simple.

### 1.1 Layered architecture

```
┌─────────────────────────────────────────────────────────────┐
│ L6  PRESENTATION      Plotly Dash app (layout, callbacks,   │
│                       theme, charts, Benchmark Lab tab)     │
├─────────────────────────────────────────────────────────────┤
│ L5  SERVICE / API     services.py — functions the UI calls: │
│                       get_latest, get_series, get_alerts,   │
│                       get_health, run_benchmark             │
├─────────────────────────────────────────────────────────────┤
│ L4  CACHING           cache.py — Redis cache-aside, TTL,    │
│                       hit/miss counters, graceful fallback  │
├─────────────────────────────────────────────────────────────┤
│ L3  PROCESSING        detect.py (static, adaptive, fault),  │
│                       aggregate.py (pipelines),             │
│                       health.py (score), replay.py (clock)  │
├─────────────────────────────────────────────────────────────┤
│ L2  STORAGE           MongoDB: readings, alerts, benchmarks │
│                       Redis: cache, counters, sim clock     │
├─────────────────────────────────────────────────────────────┤
│ L1  INGESTION         ingest.py — parse, clean, bulk insert │
├─────────────────────────────────────────────────────────────┤
│ L0  DATA SOURCE       AirQualityUCI.csv (public dataset)    │
└─────────────────────────────────────────────────────────────┘
```

### 1.2 Runtime diagram

```
 CSV ──ingest.py──► MongoDB.readings (+indexes)
                          ▲   │
                          │   ▼
   replay.py (worker) ── reads next hour ── detect.py ──► MongoDB.alerts
        │                                         │
        ├── sets sim:clock ───────────┐           └──► Redis counters
        ▼                             ▼
                                   Redis  ◄── cache-aside ──┐
                                                            │
        Dash app (app/main.py) ── services.py ── cache.py ──┘
                 ▲                      └──► MongoDB (on miss)
                 │ dcc.Interval
              Browser
```

**Process model:** `python -m app.main` (Dash) and `python -m app.replay` (worker). For simplicity the worker can alternatively run as a background thread inside the Dash process (`REPLAY_IN_PROCESS=true`), which is the default for demos.

## 2. Technology stack

| Concern | Choice | Notes |
|---|---|---|
| Language | Python 3.11+ | |
| Database | MongoDB 7 (single node) | Flexible documents, bulk writes, aggregation framework |
| Cache | Redis 7 | Cache-aside, counters, simulated clock |
| Driver | `pymongo`, `redis` | |
| Data | `pandas` | CSV parsing/cleaning only |
| UI | `dash`, `plotly`, `dash-bootstrap-components` | |
| Config | `pyyaml`, `python-dotenv` | |
| Tests | `pytest` | |
| Infra | Docker Compose | MongoDB + Redis |

`requirements.txt`:
```
dash>=2.17
plotly>=5.22
dash-bootstrap-components>=1.6
pandas>=2.2
numpy>=1.26
pymongo>=4.7
redis>=5.0
pyyaml>=6.0
python-dotenv>=1.0
pytest>=8.0
```

## 3. Repository structure

```
thrumsense/
├── app/
│   ├── main.py            # Dash entry point, layout, callbacks
│   ├── config.py          # env + yaml loading
│   ├── db.py              # Mongo client, collection handles, index helpers
│   ├── cache.py           # Redis cache-aside wrapper
│   ├── ingest.py          # CSV → MongoDB
│   ├── detect.py          # static, adaptive, fault detectors
│   ├── aggregate.py       # hourly/daily pipelines
│   ├── health.py          # sensor health score
│   ├── replay.py          # sim clock + stream loop
│   ├── services.py        # UI-facing service layer
│   ├── benchmark.py       # benchmark runner
│   └── ui/
│       ├── layout.py
│       ├── charts.py
│       └── callbacks.py
├── assets/
│   ├── style.css          # design tokens (see DESIGN.md)
│   └── theme.js           # optional clientside helpers
├── config/
│   └── thresholds.yaml
├── data/
│   └── AirQualityUCI.csv  # download from UCI (not committed)
├── tests/
│   ├── test_ingest.py
│   ├── test_detect.py
│   └── test_aggregate.py
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── README.md  PRD.md  TECHNICAL.md  DESIGN.md
```

## 4. Data model

### 4.1 `readings` (one document per timestamp × sensor)
```json
{
  "timestamp": "ISODate(2004-03-10T18:00:00Z)",
  "sensor_id": "PT08.S1(CO)",
  "kind": "raw_sensor",
  "value": 1360.0,
  "unit": "sensor_response",
  "source": "UCI Air Quality"
}
```
- `kind` ∈ `raw_sensor` | `reference` | `weather`.
- Missing values (`-200`) are stored with `value: null` so data-quality and dropout detection can see them.
- Why long format: sensor types may vary in fields, per-sensor queries are simple, matches the review's `sensor_id` + `timestamp` plan.

**Indexes**
```python
readings.create_index([("sensor_id", 1), ("timestamp", 1)])   # compound: sensor + time window
readings.create_index([("timestamp", 1)])                      # time-only scans
```
For benchmarking, `db.drop_indexes()` / `db.create_indexes()` toggle these.

### 4.2 `alerts`
```json
{
  "timestamp": "ISODate(...)",
  "sensor_id": "CO(GT)",
  "type": "THRESHOLD_HIGH | ADAPTIVE_SPIKE | SENSOR_DROPOUT | FLATLINE",
  "severity": "info | warning | critical",
  "value": 11.9,
  "expected_low": 0.3,
  "expected_high": 8.2,
  "rule": "p99 upper threshold (8.2)",
  "explanation": "CO(GT) was 11.9, above its p99 limit 8.2",
  "created_at": "ISODate(...)"
}
```
Index: `{timestamp: -1}`, `{sensor_id: 1, timestamp: -1}`.

### 4.3 `benchmarks`
```json
{
  "run_id": "uuid", "ran_at": "...", "dataset_rows": 121654,
  "query": "sensor_window", "condition": "index+cache_hit",
  "iterations": 50, "mean_ms": 0.0, "median_ms": 0.0, "p95_ms": 0.0
}
```
(Example fields only; values are produced by running the benchmark.)

### 4.4 Redis keys
| Key | Type | TTL | Purpose |
|---|---|---|---|
| `sim:clock` | string (ISO ts) | none | Current simulated time |
| `sim:state` | hash (`running`, `speed`) | none | Replay controls |
| `latest:{sensor}` | string JSON | 60 s | Latest reading ≤ sim clock |
| `stats:{sensor}:{gran}:{from}:{to}` | string JSON | 60 s | Aggregation result |
| `alerts:count:{sensor}` | int | none | Alert counter |
| `alerts:recent` | list (cap 50) | none | Latest alert summaries |
| `cache:hits` / `cache:misses` | int | none | Hit-ratio KPI |

## 5. Algorithms

### 5.1 Ingestion (`ingest.py`)
1. `pd.read_csv(path, sep=";", decimal=",")`; drop fully empty columns/rows.
2. `timestamp = pd.to_datetime(Date + " " + Time.str.replace(".", ":"), format="%d/%m/%Y %H:%M:%S")`.
3. Replace `-200` with `NaN`.
4. Melt wide → long on the 13 variables.
5. `insert_many(..., ordered=False)` in batches of 5,000.
6. Create indexes. Print row counts and per-column missing %.

### 5.2 Threshold derivation (static)
At ingest (or first run), per variable compute the 1st and 99th percentile of non-null values → `low`, `high`. `thresholds.yaml` may override per variable:
```yaml
defaults:
  method: percentile
  low_pct: 1
  high_pct: 99
adaptive:
  window_hours: 24
  z_limit: 3.5
fault:
  dropout_hours: 3
  flatline_hours: 4
overrides:
  # "T": { low: -5, high: 40 }
```
These are tunable starter values, not values from the review.

### 5.3 Adaptive detector
Rolling window of the previous *W* valid values: `med = median(w)`, `mad = median(|w − med|)`, `z = 0.6745 · (x − med) / mad` (skip if `mad == 0`). Flag if `|z| > z_limit`.

### 5.4 Fault rules
- **Dropout:** consecutive nulls ≥ `dropout_hours`.
- **Flatline:** consecutive identical non-null values ≥ `flatline_hours`.

### 5.5 Severity
| Condition | Severity |
|---|---|
| One of threshold/adaptive fires | info |
| Both fire, or any fault rule | warning |
| Both fire and value beyond 1.5× limit, or dropout ≥ 2× limit | critical |

### 5.6 Health score
Over the trailing 24 simulated hours per sensor:
```
score = 100 − 40·missing_ratio − 40·min(1, alert_ratio·k) − 20·flatline_flag
clamped to [0, 100]
```
Bands: ≥ 80 OK (green), 50–79 Watch (amber), < 50 Faulty (red). Fleet score = mean of sensor scores. Weights are tunable; document final values.

### 5.7 Replay loop (`replay.py`)
```
every tick = 1s / speed:
    clock += 1 hour
    rows = readings where timestamp == clock
    for each row: detect → insert alerts → incr Redis counters → invalidate latest:{sensor}
    set sim:clock
```
Detectors keep a small in-memory rolling state per sensor (rebuilt from history on start/jump).

### 5.8 Cache-aside (`cache.py`)
```python
def cached(key, ttl, loader):
    try:
        v = r.get(key)
        if v is not None: r.incr("cache:hits"); return json.loads(v)
    except RedisError: return loader()          # Redis down → fall through
    r.incr("cache:misses")
    result = loader()
    r.setex(key, ttl, json.dumps(result, default=str))
    return result
```

### 5.9 Aggregation pipeline (daily example)
```python
[
 {"$match": {"sensor_id": s, "timestamp": {"$gte": t0, "$lte": t1}, "value": {"$ne": None}}},
 {"$group": {"_id": {"$dateTrunc": {"date": "$timestamp", "unit": "day"}},
             "min": {"$min": "$value"}, "max": {"$max": "$value"}, "avg": {"$avg": "$value"}}},
 {"$sort": {"_id": 1}}
]
```
Hourly uses `unit: "hour"`.

### 5.10 Benchmark design (`benchmark.py`)
Queries: **Q1** latest reading for a sensor · **Q2** sensor readings in a 7-day window · **Q3** daily summary for a month.
Conditions: **C1** no indexes · **C2** indexes · **C3** indexes, no cache · **C4** indexes + cache (report hit and miss separately).
Procedure: warm-up 5 runs discarded, then N=50 runs, `time.perf_counter()`, record mean/median/p95. Run on the original data and on an optional scaled copy (clearly labelled synthetic). Use identical hardware and data across conditions. Use `explain("executionStats")` to show `COLLSCAN` vs `IXSCAN` in the report.
**No results are pre-filled; the report must use what the app measures.**

## 6. Service layer (`services.py`)
| Function | Returns | Uses cache |
|---|---|---|
| `get_sim_state()` | clock, running, speed | no |
| `get_latest(sensor)` | latest value ≤ clock | yes |
| `get_series(sensor, start, end)` | list of (ts, value) | no (chart data) |
| `get_stats(sensor, gran, start, end)` | min/max/avg buckets | yes |
| `get_alerts(sensor=None, limit=50)` | alerts ≤ clock | partial |
| `get_health()` | per-sensor + fleet score | yes (short TTL) |
| `run_benchmark(params)` | result rows | no |

## 7. Dashboard callbacks
| Trigger | Action |
|---|---|
| `dcc.Interval` | refresh KPIs, alert feed, health grid, chart |
| Sensor/range dropdowns | re-query series and stats |
| Play/Pause/Speed buttons | write `sim:state` |
| Scrubber | set `sim:clock`, rebuild detector state |
| Health tile click | set selected sensor |
| Theme toggle | clientside: set `data-theme`, swap Plotly template |
| Run benchmark | call `run_benchmark`, render bar chart |

## 8. Configuration (`.env`)
```
MONGO_URI=mongodb://localhost:27017
MONGO_DB=thrumsense
REDIS_URL=redis://localhost:6379/0
CACHE_TTL_SECONDS=60
REPLAY_IN_PROCESS=true
REPLAY_SPEED=1
DATA_PATH=data/AirQualityUCI.csv
```

## 9. Testing strategy
| Test | Checks |
|---|---|
| `test_ingest` | `-200` → null; timestamp parse; expected counts |
| `test_detect` | Injected spike, dropout and flatline are flagged; clean data is not |
| `test_aggregate` | Min/max/avg match pandas on the same slice |
| Manual | Kill Redis → app still works; replay pause/resume; theme toggle |

## 10. Deployment
`docker-compose.yml`:
```yaml
services:
  mongo:
    image: mongo:7
    ports: ["27017:27017"]
    volumes: [mongo_data:/data/db]
  redis:
    image: redis:7
    ports: ["6379:6379"]
volumes:
  mongo_data:
```
App runs locally with `python -m app.main`. Optional Dockerfile for the app is future work.

## 11. Security and ethics
No personal data; public academic dataset (cite De Vito et al., 2008). Bind services to localhost; no credentials in repo; `.env` ignored.

## 12. Known limitations
Single node; historical hourly data (simulated live); rule-based detection; thresholds, TTLs and weights are tunable defaults; performance results come from measurement and depend on hardware.
