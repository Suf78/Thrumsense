# Product Requirements Document — Thrumsense

**Project:** Real-Time IoT Sensor Monitoring System
**Course:** Microproject (E1CSA 363) · Alliance School of Advanced Computing, Alliance University · Batch 2024–2028 · Review II
**Team:** Akshaya R, Bibi Sufiya Shariff, Pooja G, Likhitha Devan M
**Version:** 1.0 · **Date:** 11 Oct 2026 · **Status:** Draft for build

---

## 1. Summary
Thrumsense is a NoSQL-backed monitoring prototype that ingests public sensor data (UCI Air Quality), stores it as time-oriented documents in MongoDB, detects abnormal readings and sensor faults, caches hot data in Redis, and presents everything in an interactive Plotly Dash dashboard. A **replay engine** streams the historical data as if it were live, so the system demonstrates real-time behaviour without hardware.

## 2. Problem
- Sensors generate continuous, high-volume data; manual checking is too slow.
- Failures (dropouts, stuck values) and spikes go unnoticed.
- Most academic work focuses on detection accuracy, not on schema design, indexing, caching and query speed.

## 3. Goals and non-goals

### Goals
1. Ingest and clean the UCI Air Quality dataset into MongoDB.
2. Detect anomalies automatically and show alerts with explanations.
3. Serve time-window and aggregation queries quickly through the dashboard.
4. **Measure** the effect of indexes and Redis caching (no assumed numbers).
5. Deliver a polished, demo-ready UI in 1–2 days.

### Non-goals
- Physical hardware, MQTT brokers, production multi-node clusters.
- Trained ML models.
- Authentication, multi-tenant support, mobile app.

## 4. Users and personas
| Persona | Need |
|---|---|
| Facility/plant operator | Know instantly if something is wrong and where |
| IoT administrator | See which sensors are faulty/drifting |
| Reliability/data analyst | Query trends by time window; compare sensors; see performance evidence |
| Evaluator (course review) | Understand design choices and see measured results |

## 5. Novelty (what makes this more than "CSV → chart")
| # | Feature | Why it's different |
|---|---|---|
| N1 | **Replay engine / sim clock** | Turns a historical CSV into a live-feeling stream with speed control and a time-travel scrubber. Addresses the "real-time but no hardware" gap honestly |
| N2 | **Hybrid anomaly detection** — static percentile thresholds + adaptive rolling robust z-score (median/MAD) + **sensor-fault rules** (dropout and flatline) | Distinguishes *a spike in the world* from *a broken sensor*; still lightweight and explainable (no ML) |
| N3 | **Explainable alerts** | Every alert states the rule that fired, the value, the expected range, and a severity |
| N4 | **Sensor Health Score (0–100)** per sensor and fleet | One number operators can scan; built from missing-rate, alert-rate and flatline penalties |
| N5 | **In-app Benchmark Lab** | One-click latency comparison: no-index vs index, cache-miss vs cache-hit; results saved to MongoDB and charted. Fills the research gap on schema/index/cache evaluation |
| N6 | **Raw-vs-reference awareness** | Handles UCI raw sensor responses (`PT08.*`) separately from certified reference values (`*(GT)`); shows sensor-vs-reference drift view |

## 6. Functional requirements

Priority: **P0** must have · **P1** should · **P2** nice.

### 6.1 Ingestion & cleaning
| ID | Requirement | P |
|---|---|---|
| F1 | Parse `AirQualityUCI.csv` (`;` delimiter, decimal comma, drop empty trailing columns) | P0 |
| F2 | Combine `Date` (`DD/MM/YYYY`) + `Time` (`HH.MM.SS`) into one timestamp | P0 |
| F3 | Convert `-200` to null | P0 |
| F4 | Bulk-insert into MongoDB as one document per (timestamp, sensor) | P0 |
| F5 | Create indexes on `timestamp` and `sensor_id` (compound) | P0 |
| F6 | Idempotent re-run (drop & reload flag) | P1 |

### 6.2 Detection & alerts
| ID | Requirement | P |
|---|---|---|
| F7 | Static thresholds per variable, derived from data percentiles (default p1/p99) and overridable in `config/thresholds.yaml` | P0 |
| F8 | Adaptive detector: rolling 24-hour median/MAD z-score; flag when abs(z) exceeds a configurable limit | P1 |
| F9 | Fault rules: missing run of ≥ N hours → `SENSOR_DROPOUT`; identical value for ≥ N hours → `FLATLINE` | P0 |
| F10 | Severity: `info` (1 rule), `warning` (2 rules or fault), `critical` (threshold + adaptive agree, or long dropout) | P1 |
| F11 | Write alerts to `alerts` collection with explanation fields | P0 |
| F12 | Increment alert counters in Redis | P0 |

### 6.3 Caching & aggregation
| ID | Requirement | P |
|---|---|---|
| F13 | Cache-aside for latest values and hourly/daily stats with TTL (default 60 s) | P0 |
| F14 | Mongo aggregation pipelines: hourly/daily min, max, avg per sensor and range | P0 |
| F15 | Cache hit/miss counters exposed in UI | P1 |

### 6.4 Replay
| ID | Requirement | P |
|---|---|---|
| F16 | Replay worker advances a simulated clock (stored in Redis) by 1 hour per tick; speed 1×/10×/60× | P0 |
| F17 | Play / pause / reset controls; scrubber to jump to any time | P1 |
| F18 | All dashboard queries are bounded by the sim clock | P0 |

### 6.5 Dashboard
| ID | Requirement | P |
|---|---|---|
| F19 | KPI strip: sensors OK, active alerts, data quality %, fleet health | P0 |
| F20 | Time-series chart with threshold band and anomaly markers | P0 |
| F21 | Live alert feed with explanation | P0 |
| F22 | Sensor health grid, click to drill down | P0 |
| F23 | Filters: sensor and time range | P0 |
| F24 | Hourly/daily summary view and multi-sensor comparison | P1 |
| F25 | Dark/light toggle, animations (see DESIGN.md) | P1 |
| F26 | Benchmark Lab tab | P0 |

### 6.6 Benchmarking
| ID | Requirement | P |
|---|---|---|
| F27 | Run three queries (latest reading; sensor + time window; daily summary) N times each under 4 conditions (no index, index, index + no cache, index + cache) | P0 |
| F28 | Report mean, median, p95 latency and dataset size; store runs | P0 |
| F29 | Export results as CSV for the report | P1 |

## 7. Non-functional requirements
| Area | Target |
|---|---|
| Performance | Dashboard interactions under ~1 s on the demo laptop (to be *measured*, not assumed) |
| Reliability | App works when Redis is down (falls back to Mongo, shows "cache offline") |
| Usability | Key status understandable in 3 s; WCAG AA contrast; status never colour-only |
| Portability | `docker compose up` brings up MongoDB + Redis; app runs with Python 3.11+ |
| Reproducibility | Fixed random seeds, documented dataset version, benchmark script versioned |
| Scope | Single node, 8 GB RAM laptop |

## 8. Data requirements
- Source: UCI Air Quality, 9,358 hourly rows, 15 columns, Mar 2004 – Feb 2005.
- Sensors treated as 13 measurement variables: 5 raw sensor responses, 5 reference values, T, RH, AH.
- `-200` = missing. Raw sensor responses are **not** concentrations; the UI labels them "sensor response".

## 9. Success metrics
| Metric | How measured |
|---|---|
| Ingestion completes | 9,358 rows → expected documents in Mongo (13 variables × rows, minus nulls) |
| Detection works | Injected synthetic faults (spike, dropout, flatline) are caught — test script |
| Index effect | Benchmark Lab ratio, measured |
| Cache effect | Hit vs miss latency, measured |
| Demo-readiness | Full replay demo runs end-to-end without manual DB commands |

## 10. Risks
| Risk | Mitigation |
|---|---|
| Only 1–2 days | Single-process Dash app, minimal services, scoped P0 list, AI-assisted scaffolding |
| Dataset is historical | Replay engine; state this limitation openly |
| Thresholds not specified in the review | Percentile-derived defaults, documented and overridable |
| Benchmark on 9k rows may show small differences | Also run a scaled copy (e.g. ×50 synthetic duplicates with shifted timestamps) and clearly label it |
| Redis/Mongo setup issues on laptops | Docker Compose + fallback modes |

## 11. Milestones (2-day plan)
| Block | Deliverable |
|---|---|
| Day 1 AM | Repo, docker-compose, ingestion, indexes |
| Day 1 PM | Detectors, alerts, aggregation, Redis cache |
| Day 2 AM | Replay engine, dashboard layout, theme |
| Day 2 PM | Benchmark Lab, tests, README screenshots, rehearsal |

## 12. Out of scope / future work
Live MQTT ingestion, multi-node Cassandra comparison, ML detectors, email/Telegram notifications, MongoDB native time-series collections, auth.

## 13. Open questions
- Which exact variables are shown as default sensors in the demo? (Suggest `PT08.S1(CO)`, `T`, `CO(GT)`.)
- Mentor name, review date and batch number — blank in the review deck, to be filled.
