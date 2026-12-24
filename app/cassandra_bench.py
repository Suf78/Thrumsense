import logging
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
import numpy as np

from app.config import CASSANDRA_ENABLED, CASSANDRA_HOSTS, CASSANDRA_KEYSPACE
from app.db import get_readings_col

logger = logging.getLogger(__name__)


def get_cassandra_session():
    """Connect to Cassandra cluster and ensure keyspace/table exist. Returns None if offline."""
    if not CASSANDRA_ENABLED:
        return None
    try:
        from cassandra.cluster import Cluster
        cluster = Cluster(CASSANDRA_HOSTS, connect_timeout=2.0)
        session = cluster.connect()
        session.execute(
            f"CREATE KEYSPACE IF NOT EXISTS {CASSANDRA_KEYSPACE} "
            "WITH replication = {'class': 'SimpleStrategy', 'replication_factor': 1}"
        )
        session.set_keyspace(CASSANDRA_KEYSPACE)
        session.execute(
            """
            CREATE TABLE IF NOT EXISTS readings_by_sensor (
                sensor_id text,
                bucket_month text,
                timestamp timestamp,
                kind text,
                value double,
                unit text,
                PRIMARY KEY ((sensor_id, bucket_month), timestamp)
            ) WITH CLUSTERING ORDER BY (timestamp DESC)
            """
        )
        return session
    except Exception as e:
        logger.info("Cassandra unavailable (%s). Skipping Cassandra comparison.", e)
        return None


def sync_sample_to_cassandra(session, sensor_id: str, limit: int = 1000) -> int:
    """Copy sensor readings from MongoDB into Cassandra's partitioned time-series table."""
    docs = list(
        get_readings_col()
        .find({"sensor_id": sensor_id, "value": {"$ne": None}})
        .sort("timestamp", 1)
        .limit(limit)
    )
    stmt = session.prepare(
        "INSERT INTO readings_by_sensor (sensor_id, bucket_month, timestamp, kind, value, unit) "
        "VALUES (?, ?, ?, ?, ?, ?)"
    )
    for d in docs:
        ts: datetime = d["timestamp"]
        bucket = ts.strftime("%Y-%m")
        session.execute(stmt, (d["sensor_id"], bucket, ts, d.get("kind", ""), float(d["value"]), d.get("unit", "")))
    return len(docs)


def run_cassandra_benchmark(
    iterations: int = 50,
    sensor_id: str = "PT08.S1(CO)",
    run_id: str = "cass",
    ran_at: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Benchmark Q1 (latest reading) and Q2 (7-day window) on Apache Cassandra.
    Returns empty list if Cassandra is disabled or unreachable.
    """
    session = get_cassandra_session()
    if session is None:
        return []

    dataset_rows = sync_sample_to_cassandra(session, sensor_id=sensor_id)
    latest_doc = get_readings_col().find_one({"sensor_id": sensor_id}, sort=[("timestamp", -1)])
    clock = latest_doc["timestamp"] if latest_doc else datetime(2004, 3, 17, 18, 0, 0)
    bucket = clock.strftime("%Y-%m")
    t0 = clock - timedelta(days=7)

    q1_stmt = session.prepare(
        "SELECT timestamp, value FROM readings_by_sensor "
        "WHERE sensor_id = ? AND bucket_month = ? AND timestamp <= ? LIMIT 1"
    )
    q2_stmt = session.prepare(
        "SELECT timestamp, value FROM readings_by_sensor "
        "WHERE sensor_id = ? AND bucket_month = ? AND timestamp >= ? AND timestamp <= ?"
    )

    queries = {
        "Q1_latest": lambda: list(session.execute(q1_stmt, (sensor_id, bucket, clock))),
        "Q2_7day_window": lambda: list(session.execute(q2_stmt, (sensor_id, bucket, t0, clock))),
    }

    results: List[Dict[str, Any]] = []
    ts_str = ran_at or datetime.utcnow().isoformat()
    for q_name, q_func in queries.items():
        for _ in range(5):
            q_func()
        timings: List[float] = []
        for _ in range(iterations):
            start_t = time.perf_counter()
            q_func()
            timings.append((time.perf_counter() - start_t) * 1000.0)
        results.append({
            "run_id": run_id,
            "ran_at": ts_str,
            "dataset_rows": dataset_rows,
            "query": q_name,
            "condition": "C6_cassandra",
            "iterations": iterations,
            "mean_ms": round(float(np.mean(timings)), 3),
            "median_ms": round(float(np.median(timings)), 3),
            "p95_ms": round(float(np.percentile(timings, 95)), 3),
        })
    return results
