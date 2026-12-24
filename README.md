# Thrumsense — Real-Time IoT Sensor Monitoring System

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

## 2. What's novel
1. **Replay engine** — streams the historical CSV as a live feed (speed control + time-travel scrubber), so "real-time" works without hardware.
2. **Hybrid, explainable detection** — percentile thresholds + adaptive robust z-score + **sensor-fault rules** (dropout, flatline). Separates "the world changed" from "the sensor broke".
3. **Sensor Health Score (0–100)** per sensor and for the fleet.
4. **Benchmark Lab** — one-click latency comparison: no index vs index, cache miss vs hit.
5. **Raw vs reference awareness** — UCI raw sensor responses are never mistaken for true concentrations.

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

Full details: [TECHNICAL.md](TECHNICAL.md). Requirements: [PRD.md](PRD.md). Look & feel: [DESIGN.md](DESIGN.md).

## 5. Tech stack
Python 3.11+ · MongoDB 7 · Redis 7 / Upstash Redis · Plotly Dash + dash-bootstrap-components · pandas/numpy · PyMongo · redis-py · PyYAML · pytest · Docker Compose.

## 6. Dataset — UCI Air Quality
- 9,358 hourly rows, 15 columns, March 2004 – February 2005
- 5 metal-oxide sensor responses + certified reference pollutant values + T / RH / AH
- Collected by a chemical multisensor device at road level in a polluted Italian city (De Vito et al., 2008; UCI ML Repository)
- Missing values are `-200` → stored as `null`
- Raw `PT08.*` columns are sensor responses, **not** concentrations
- Download from the [UCI Machine Learning Repository](https://archive.ics.uci.edu/dataset/360/air+quality) and place it at `data/AirQualityUCI.csv` (file uses `;` separators and decimal commas — the loader handles this)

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
| All values look like numbers like 1,3 | CSV decimal comma not parsed — use `decimal=","` |
| Charts show -200 | Ingestion step skipped or failed |

## 10. Empirical benchmark evaluation results

Performance numbers are **measured directly on the live system** via the in-app Benchmark Lab (`app/benchmark.py`), not hard-coded or assumed. Each test executed across $N=50$ measured runs following 5 discarded warm-up iterations:

### Measured Query Latencies (50 iterations)

| Query | Condition | Mean (ms) | Median (ms) | P95 (ms) | Speedup vs No-Index |
|---|---|---|---|---|---|
| **Q1: Latest Reading** | **C1: No Index (`COLLSCAN`)** | 75.44 ms | 70.83 ms | 119.29 ms | Baseline |
| | **C2: Compound Index (`IXSCAN`)** | 2.83 ms | 2.77 ms | 3.67 ms | **~27× faster** |
| | **C3: Index + Cache Miss** | 8.10 ms | 7.18 ms | 14.33 ms | ~9× faster |
| | **C4: Index + Cache Hit (Redis RAM)** | 2.06 ms | 2.07 ms | 2.69 ms | **~37× faster** |
| **Q2: 7-Day Window Scan** | **C1: No Index (`COLLSCAN`)** | 82.46 ms | 80.07 ms | 114.47 ms | Baseline |
| | **C2: Compound Index (`IXSCAN`)** | 6.87 ms | 6.66 ms | 8.93 ms | **~12× faster** |
| | **C3: Index + Cache Miss** | 63.97 ms | 63.83 ms | 80.19 ms | ~1.3× faster |
| | **C4: Index + Cache Hit (Redis RAM)** | 2.44 ms | 2.13 ms | 4.47 ms | **~34× faster** |
| **Q3: 30-Day Aggregation** | **C1: No Index (`COLLSCAN`)** | 89.29 ms | 91.59 ms | 118.05 ms | Baseline |
| | **C2: Compound Index (`IXSCAN`)** | 9.40 ms | 7.28 ms | 14.73 ms | **~9.5× faster** |
| | **C3: Index + Cache Miss** | 11.11 ms | 11.34 ms | 15.49 ms | ~8× faster |
| | **C4: Index + Cache Hit (Redis RAM)** | 1.97 ms | 1.91 ms | 2.63 ms | **~45× faster** |

### Key Findings
1. **Compound Index Impact (`IXSCAN` vs `COLLSCAN`):** Adding the compound B-Tree index on `("sensor_id", 1), ("timestamp", 1)` reduces latest-reading point lookup latency from **75.4 ms down to 2.8 ms** (~27× speedup) by bypassing full collection scans.
2. **Redis In-Memory Cache Impact:** For analytical pipeline queries (Q3), caching aggregated buckets in Redis drops execution time from **9.4 ms down to 2.0 ms** (~4.8× over indexed queries, ~45× over unindexed queries).
3. **Cache-Miss Penalty:** Cache-miss latency reflects the cold-write overhead of serializing and populating Redis keys (`SETEX`) on the first read.

## 11. Limitations
- Single node, no multi-node cluster
- Historical hourly data replayed as "live"; no physical hardware
- Rule-based detection, no trained ML
- Thresholds, TTLs and health-score weights are tunable defaults chosen by the team
- Benchmark differences on ~9k rows may be small; a clearly labelled scaled copy can be used

## 12. Optional extensions (implemented, opt-in via `.env`)
- **MongoDB native time-series collection (`readings_ts`):** Enabled via `TIMESERIES_ENABLED=true` and benchmarked as `C5_mongo_timeseries`.
- **ML anomaly detector (`app/ml_detect.py`):** `scikit-learn` Isolation Forest running alongside rule-based detectors (`ML_ENABLED=true`).
- **Email & Telegram alerts (`app/notify.py`):** Free SMTP (e.g., Gmail App Password / Mailtrap) and Telegram Bot API alerts with severity filtering and cooldowns.
- **MQTT live ingestion (`app/mqtt_ingest.py`):** `docker compose --profile mqtt up -d` starts Eclipse Mosquitto; run `--subscribe` and `--publish` for live MQTT streaming.
- **Apache Cassandra comparison (`app/cassandra_bench.py`):** `docker compose --profile cassandra up -d` + `CASSANDRA_ENABLED=true` benchmarks Cassandra against MongoDB in Benchmark Lab.
- **Authentication (`app/auth.py`):** Set `AUTH_ENABLED=true` in `.env` to gate the dashboard behind `/login`.

## 13. References
- De Vito, S. et al. (2008). *On field calibration of an electronic nose for benzene estimation in an urban pollution monitoring scenario.* Sensors and Actuators B. UCI ML Repository — Air Quality dataset. (Verify the full citation and URL before final submission.)
- *IoT Sensor Monitoring Review II* presentation (project material).
