# Thrumsense: Real-Time IoT Sensor Monitoring System

> A NoSQL-backed monitoring prototype that stores sensor readings in MongoDB, detects anomalies **and broken sensors**, caches hot data in Redis, and shows everything on a dark/light Plotly Dash dashboard, with a built-in **replay engine** and **Benchmark Lab**.

**Course:** Microproject (E1CSA 363) · **Institution:** Alliance School of Advanced Computing, Alliance University · **Batch:** 2024–2028 · **Review:** II
**Mentor:** Dr. Subrata Pain

## Team
- Akshaya R
- Bibi Sufiya Shariff
- Pooja G
- Likhitha Devan M

---

## Preview

![Dashboard, dark theme](docs/screenshots/dashboard-dark.png)

| Light Theme | Alert Explanation | Benchmark Lab |
|---|---|---|
| ![Dashboard, light theme](docs/screenshots/dashboard-light.png) | ![Alert explanation](docs/screenshots/alerts.png) | ![Benchmark Lab](docs/screenshots/benchmark.png) |

![Thrumsense live replay demo](docs/screenshots/demo.gif)

## 1. Why this project
IoT sensors emit constant streams. Manual monitoring is slow, failures go unnoticed, and many studies focus on detection accuracy while ignoring **schema design, indexing, caching and query speed**. Thrumsense puts storage, detection and visualisation in one small prototype and **measures** the database choices.

## 2. What approach and why this approach

**What's novel:** Thrumsense separates real pollution spikes from broken sensors and measures the effect of each database choice.

| Area | What we built | Why this approach |
|---|---|---|
| **Data Model** | Long format in MongoDB (`readings`: one document per timestamp and sensor) plus a native time-series collection (`readings_ts`). | Different sensors can have different units and missing hours. Long format avoids sparse 15-column rows and works naturally with a compound index on `(sensor_id, timestamp)`. |
| **Live Streaming** | An in-process **Replay Engine** advancing a simulated clock (`sim:clock`) in Redis. | Allows real-time demoing (play, pause, 1x/10x/60x speeds) on historical CSV data without physical IoT hardware. All dashboard queries are bounded by `sim:clock` so the UI never peeks ahead. |
| **Anomaly Detection** | Hybrid rules: static percentiles (`p1`/`p99`), a 24-hour rolling **Median/MAD** robust z-score, hardware fault rules (`SENSOR_DROPOUT`, `FLATLINE`), and an optional Isolation Forest. | Mean and standard deviation get distorted by single huge spikes. Median and MAD stay stable, and explicit rules separate *air pollution spikes* from *broken sensors* while explaining the exact limit violated. |
| **Caching** | **Redis Cache-Aside** with a 60-second TTL and automatic fallback to MongoDB. | Keeps repeated dashboard reads fast (about 2 ms from RAM) while ensuring the app still works without crashing if Redis is offline. |
| **Benchmarking** | An in-app **Benchmark Lab** running 3 queries across 5 conditions (`C1` to `C5`). | Proves the effect of indexes and caching using real measured latencies on your hardware instead of guessed numbers. |
| **Sensor Awareness** | Raw sensor responses (`PT08.*`) are tagged and labeled separately from certified reference values (`*(GT)`). | Raw metal-oxide electrical responses are not true gas concentrations; keeping them distinct prevents misleading charts. |

## 3. Features
- Clean and bulk-load UCI Air Quality into MongoDB (`readings` + native time-series `readings_ts`)
- Time-window and per-sensor queries; hourly/daily min/max/avg
- Hybrid anomaly detection: percentile bounds + adaptive robust z-score + hardware fault rules + optional Isolation Forest (`app/ml_detect.py`)
- Alerts with rule, value, expected range, severity, and optional SMTP Email / Telegram notifications (`app/notify.py`)
- Redis cache-aside with hit/miss KPI (and fallback if Redis is offline)
- Optional MQTT live ingestion (`app/mqtt_ingest.py` + Mosquitto profile) and Apache Cassandra comparison (`app/cassandra_bench.py` + Cassandra profile)
- Optional session-based dashboard authentication (`app/auth.py`, enabled via `AUTH_ENABLED=true`)
- Dashboard: KPI strip, time-series with threshold band & anomaly markers, alert feed, clickable health grid, Benchmark Lab, dark/light theme

## 4. Architecture

```
 UCI CSV ─► ingest.py ─► MongoDB (readings, alerts, benchmarks)
                              ▲
   replay.py (sim clock) ─► detect.py ─► alerts + Redis counters
                              │
 Dash UI ─► services.py ─► cache.py (Redis, cache-aside) ─► MongoDB on miss
```

| Layer | Component | Responsibility |
|---|---|---|
| L0 | CSV dataset | Public source data |
| L1 | `ingest.py` | Parse, clean, timestamp, bulk insert |
| L2 | MongoDB, Redis | Persistent storage; cache/counters/sim clock |
| L3 | `detect.py`, `aggregate.py`, `health.py`, `replay.py` | Processing |
| L4 | `cache.py` | Cache-aside with TTL |
| L5 | `services.py` | UI-facing functions |
| L6 | Dash app | Visualisation and controls |

## 5. Tech stack
Python 3.11+ · MongoDB 7 · Redis 7 / Upstash Redis · Plotly Dash + dash-bootstrap-components · pandas/numpy · PyMongo · redis-py · PyYAML · pytest · Docker Compose.

## 6. Dataset: UCI Air Quality
- 9,358 hourly rows, 15 columns, March 2004 to February 2005
- 5 metal-oxide sensor responses + certified reference pollutant values + T / RH / AH
- Collected by a chemical multisensor device at road level in a polluted Italian city (De Vito et al., 2008; UCI ML Repository)
- Missing values are `-200` (converted to `null` at ingestion)
- Raw `PT08.*` columns are sensor responses, **not** concentrations
- Download from the [UCI Machine Learning Repository](https://archive.ics.uci.edu/dataset/360/air+quality) and place it at `data/AirQualityUCI.csv` (the file uses `;` separators and decimal commas, which the loader handles automatically)

Other candidate datasets (not implemented): Intel Berkeley Lab, Beijing air quality.

## 7. User workflow

```
Open dashboard ─► sees KPI strip: sensors OK / active alerts / data quality / fleet health
      │
      ├─ Press ▶ Replay (1×, 10×, 60×) ─► data "arrives" hour by hour, alerts slide in
      │
      ├─ Red/amber tile in Health Grid? ─► click ─► chart + alert feed filter to that sensor
      │        └─ read the explanation: rule fired, value vs expected range, severity
      │
      ├─ Change Sensor / Time-range filters ─► trends, hourly/daily summaries, comparisons
      │
      ├─ Drag the scrubber ─► time-travel to any moment in 2004–05
      │
      └─ Benchmark Lab tab ─► Run ─► latency chart: no-index vs index, cache miss vs hit
```

## 8. Quick start

### Prerequisites
Python 3.11+, Docker (for local MongoDB + Redis, or use MongoDB Atlas + Upstash Redis), 8 GB RAM.

### Steps
```bash
git clone https://github.com/Suf78/Thrumsense.git && cd Thrumsense

# 1) services (local Docker or cloud like Upstash Redis + MongoDB Atlas)
docker compose up -d

# 2) python env
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Set REDIS_URL to local or Upstash: rediss://default:<password>@<endpoint>.upstash.io:6379

# 3) data: put AirQualityUCI.csv in ./data/

# 4) load + index
python -m app.ingest --reset

# 5) run (dashboard + in-process replay worker)
python -m app.main
# open http://127.0.0.1:8050
```

### Tests
```bash
pytest -q
```

## 9. Developer guide

### Conventions
- Type hints on public functions; keep functions small and pure where possible.
- No business logic in Dash callbacks: call `services.py`.
- All thresholds/windows live in `config/thresholds.yaml`, never hard-coded.
- Always bound queries by the **sim clock**.
- Cache keys follow `latest:{sensor}` and `stats:{sensor}:{gran}:{from}:{to}`.
- Never reuse `-200`; use `None` after ingestion.

### Common tasks
| Task | Where |
|---|---|
| Add a sensor/variable | `ingest.py` variable map + thresholds override |
| Add a detection rule | `detect.py`, register in `evaluate()`; add test |
| Change colours/fonts | `assets/style.css` tokens (see DESIGN.md) |
| Change cache TTL | `.env` `CACHE_TTL_SECONDS` |
| Add benchmark query | `benchmark.py` queries dict |

### Git workflow
Branch per feature (`feat/detect`, `feat/ui`), small PRs, one reviewer, merge to `main` only when `pytest` passes.

### Troubleshooting
| Symptom | Fix |
|---|---|
| Mongo connection refused | `docker compose ps`; check `MONGO_URI` |
| Dashboard empty | Run `python -m app.ingest --reset`; check the replay clock is not at the start with replay paused |
| "cache offline" badge | Redis is down; the app still works, just slower |
| All values look like numbers like 1,3 | CSV decimal comma not parsed (use `decimal=","`) |
| Charts show -200 | Ingestion step skipped or failed |

## 10. Key code snippets (simplified)

*These snippets are simplified for readability; see the linked source files for full edge-case guards (such as `mad == 0` checks) and logging.*

### Adaptive Robust Z-Score (`app/detect.py`)
```python
sorted_w = sorted(valid_window)
mid = len(sorted_w) // 2
median = sorted_w[mid] if len(sorted_w) % 2 != 0 else (sorted_w[mid - 1] + sorted_w[mid]) / 2.0

abs_deviations = sorted([abs(v - median) for v in valid_window])
mad = abs_deviations[mid] if len(sorted_w) % 2 != 0 else (abs_deviations[mid - 1] + abs_deviations[mid]) / 2.0

z_score = 0.6745 * (value - median) / mad
```

### Redis Cache-Aside with Fallback (`app/cache.py`)
```python
def cached(key: str, ttl: int = CACHE_TTL_SECONDS, loader=None):
    r = get_redis()
    if r is not None:
        try:
            val = r.get(key)
            if val is not None:
                r.incr("cache:hits")
                return json.loads(val)
        except RedisError:
            pass  # Fall back to MongoDB if Redis is down
    result = loader()
    if r is not None and result is not None:
        r.setex(key, ttl, json.dumps(result, default=str))
    return result
```

### MongoDB Time-Bucket Aggregation (`app/aggregate.py`)
```python
[
    {"$match": {"sensor_id": sensor_id, "timestamp": {"$gte": start, "$lte": end}, "value": {"$ne": None}}},
    {"$group": {"_id": {"$dateTrunc": {"date": "$timestamp", "unit": "day"}},
                "min": {"$min": "$value"}, "max": {"$max": "$value"}, "avg": {"$avg": "$value"}}},
    {"$sort": {"_id": 1}},
]
```

## 11. Empirical benchmark evaluation results

Performance numbers are **measured directly on the live system** via the Benchmark Lab (`python -m app.benchmark --iterations 50` or the **Run Benchmark Suite (50 runs)** button in the UI), not hard-coded or assumed. Each test executed across $N=50$ measured runs following 5 discarded warm-up iterations:

### Measured Query Latencies (50 iterations)

| Query | Condition | Mean (ms) | Median (ms) | P95 (ms) | Speedup vs No-Index |
|---|---|---|---|---|---|
| **Q1: Latest Reading** | **C1: No Index (`COLLSCAN`)** | 94.40 ms | 92.96 ms | 121.93 ms | Baseline |
| | **C2: Compound Index (`IXSCAN`)** | 2.72 ms | 2.63 ms | 3.42 ms | **~35× faster** |
| | **C3: Index + Cache Miss** | 9.20 ms | 8.90 ms | 12.14 ms | ~10× faster |
| | **C4: Index + Cache Hit (Redis RAM)** | 2.47 ms | 2.35 ms | 3.33 ms | **~38× faster** |
| | **C5: MongoDB Native Time-Series** | 2.95 ms | 2.80 ms | 3.86 ms | **~32× faster** |
| **Q2: 7-Day Window Scan** | **C1: No Index (`COLLSCAN`)** | 97.80 ms | 90.80 ms | 166.94 ms | Baseline |
| | **C2: Compound Index (`IXSCAN`)** | 7.23 ms | 6.96 ms | 8.64 ms | **~14× faster** |
| | **C3: Index + Cache Miss** | 61.42 ms | 64.80 ms | 65.90 ms | ~1.6× faster |
| | **C4: Index + Cache Hit (Redis RAM)** | 3.49 ms | 3.13 ms | 5.03 ms | **~28× faster** |
| | **C5: MongoDB Native Time-Series** | 5.29 ms | 4.93 ms | 5.93 ms | **~18× faster** |
| **Q3: 30-Day Aggregation** | **C1: No Index (`COLLSCAN`)** | 86.89 ms | 90.29 ms | 104.41 ms | Baseline |
| | **C2: Compound Index (`IXSCAN`)** | 9.62 ms | 6.24 ms | 19.35 ms | **~9× faster** |
| | **C3: Index + Cache Miss** | 9.93 ms | 9.56 ms | 13.94 ms | ~9× faster |
| | **C4: Index + Cache Hit (Redis RAM)** | 1.81 ms | 1.75 ms | 2.23 ms | **~48× faster** |
| | **C5: MongoDB Native Time-Series** | 3.63 ms | 3.48 ms | 5.03 ms | **~24× faster** |

### Key Findings
1. **Compound Index Impact (`IXSCAN` vs `COLLSCAN`):** Adding the compound B-Tree index on `("sensor_id", 1), ("timestamp", 1)` reduces latest-reading point lookup latency from **94.4 ms down to 2.7 ms** (~35× speedup) by bypassing full collection scans.
2. **MongoDB Native Time-Series (`C5`):** Bucketed columnar storage in `readings_ts` speeds up 30-day aggregations (`Q3`) from **9.62 ms down to 3.63 ms** (~2.6× faster than standard indexed collections).
3. **Redis In-Memory Cache Impact:** Caching aggregated buckets in Redis drops `Q3` execution time from **9.62 ms down to 1.81 ms** (~48× over unindexed queries).
4. **Cache-Miss Penalty:** Cache-miss latency reflects the cold-write overhead of serializing and populating Redis keys (`SETEX`) on the first read.

## 12. Limitations
- Single node, no multi-node cluster
- Historical hourly data replayed as "live"; no physical hardware
- Detection is mainly rule-based, with an optional Isolation Forest; adaptive detectors wait for a full 24-hour rolling window before firing to avoid cold-start noise.
- Thresholds, TTLs and health-score weights are tunable defaults chosen by the team
- Benchmark differences on ~9k rows may be small; a clearly labelled scaled copy can be used

## 13. Optional extensions (opt-in via `.env`)
- **MongoDB native time-series collection (`readings_ts`):** Enabled via `TIMESERIES_ENABLED=true` and benchmarked as `C5_mongo_timeseries` (verified against live MongoDB 7).
- **ML anomaly detector (`app/ml_detect.py`):** `scikit-learn` Isolation Forest running alongside rule-based detectors (`ML_ENABLED=true`, verified in unit tests & replay).
- **MQTT live ingestion (`app/mqtt_ingest.py`):** `docker compose --profile mqtt up -d` starts Eclipse Mosquitto; run `--subscribe` and `--publish` for live MQTT streaming (verified against live Mosquitto container).
- **Email & Telegram alerts (`app/notify.py`):** Free SMTP (e.g., Gmail App Password / Mailtrap) and Telegram Bot API alerts with severity filtering and cooldowns (verified via unit tests with mocked SMTP; requires your own SMTP/Telegram credentials to send live).
- **Apache Cassandra comparison (`app/cassandra_bench.py`):** `docker compose --profile cassandra up -d` + `CASSANDRA_ENABLED=true` benchmarks Cassandra against MongoDB in Benchmark Lab (falls back cleanly when Cassandra is offline; requires running the Cassandra Docker profile).
- **Authentication (`app/auth.py`):** Set `AUTH_ENABLED=true` in `.env` to gate the dashboard behind `/login` (verified via Flask test client).

## 14. Technical glossary

| Term | Plain-English Meaning |
|---|---|
| **Cache-Aside** | A caching pattern where the app checks Redis first. On a miss, it reads from MongoDB, saves a copy in Redis with an expiry timer (TTL), and returns the data. |
| **COLLSCAN** | Collection Scan. MongoDB reads every single document in the collection from disk because there is no index to jump to the answer. |
| **Compound Index** | A sorted lookup structure built on two fields together (`sensor_id` and `timestamp`) so MongoDB can jump straight to a sensor and date range. |
| **Dropout** | A hardware or network failure where a sensor sends missing (`null`) values for 3 or more consecutive hours. |
| **Flatline** | A frozen sensor fault where the exact same non-null value repeats for 4 or more consecutive hours. |
| **Isolation Forest** | An unsupervised machine learning algorithm that isolates unusual values by measuring how quickly random splits separate a point from normal data. |
| **IXSCAN** | Index Scan. MongoDB uses the sorted B-Tree index to read only matching documents instead of scanning the whole collection. |
| **Long Format** | Storing one reading per `(timestamp, sensor_id)` document instead of one wide row with 13 sensor columns. |
| **MAD** | Median Absolute Deviation. A spike-resistant measure of how spread out recent values are, calculated as the median distance from the median. |
| **Native Time-Series Collection** | A special MongoDB collection (`readings_ts`) that groups measurements into time buckets internally for faster range scans and aggregations. |
| **P95 Latency** | The 95th percentile response time: 95% of test queries finished faster than this number. |
| **Percentile (`p1` / `p99`)** | The bottom 1% and top 1% cutoffs of historical readings, used as static normal boundaries. |
| **PT08.* vs *(GT)** | `PT08.*` are raw electrical responses from metal-oxide sensors; `*(GT)` are certified reference pollutant concentrations from an external analyzer. |
| **Sim Clock (`sim:clock`)** | The simulated current timestamp stored in Redis that lets the replay engine stream 2004 to 2005 data hour by hour. |
| **TTL (Time-To-Live)** | How many seconds Redis keeps a cached value before deleting it automatically. |

## 15. References
- De Vito, S. et al. (2008). *On field calibration of an electronic nose for benzene estimation in an urban pollution monitoring scenario.* Sensors and Actuators B. UCI ML Repository (Air Quality dataset).
- *IoT Sensor Monitoring Review II* presentation (project material).
