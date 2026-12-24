import time
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List
import numpy as np

from app.config import TIMESERIES_ENABLED
from app.db import (
    get_readings_col,
    get_readings_ts_col,
    get_benchmarks_col,
    create_indexes,
    drop_indexes,
    get_db,
)
from app.cache import get_redis, cached
from app.aggregate import get_aggregated_stats

def run_query_q1(sensor_id: str, clock: datetime, col=None) -> Any:
    """Q1: Latest reading for a sensor <= clock."""
    target = col if col is not None else get_readings_col()
    return target.find_one(
        {"sensor_id": sensor_id, "timestamp": {"$lte": clock}},
        sort=[("timestamp", -1)]
    )

def run_query_q2(sensor_id: str, clock: datetime, col=None) -> List[Any]:
    """Q2: Sensor readings in a 7-day window."""
    target = col if col is not None else get_readings_col()
    t0 = clock - timedelta(days=7)
    return list(target.find(
        {"sensor_id": sensor_id, "timestamp": {"$gte": t0, "$lte": clock}}
    ))

def run_query_q3(sensor_id: str, clock: datetime, col=None) -> List[Any]:
    """Q3: Daily summary for 30 days via aggregation pipeline."""
    target = col if col is not None else get_readings_col()
    t0 = clock - timedelta(days=30)
    pipeline = [
        {"$match": {"sensor_id": sensor_id, "timestamp": {"$gte": t0, "$lte": clock}, "value": {"$ne": None}}},
        {"$group": {
            "_id": {"$dateTrunc": {"date": "$timestamp", "unit": "day"}},
            "min": {"$min": "$value"},
            "max": {"$max": "$value"},
            "avg": {"$avg": "$value"}
        }},
        {"$sort": {"_id": 1}}
    ]
    return list(target.aggregate(pipeline))

def run_benchmark_suite(iterations: int = 50, sensor_id: str = "PT08.S1(CO)") -> List[Dict[str, Any]]:
    """
    Run Benchmark Lab comparing Q1, Q2, Q3 across 4 conditions (TECHNICAL §5.10):
    - C1: No indexes
    - C2: Indexes, no cache
    - C3: Indexes + cache miss
    - C4: Indexes + cache hit
    5 warm-up iterations discarded, followed by N measured runs.
    """
    first_doc = get_readings_col().find_one({}, sort=[("timestamp", -1)])
    clock = first_doc["timestamp"] if first_doc else datetime(2004, 3, 17, 18, 0, 0)
    dataset_rows = get_readings_col().count_documents({})

    run_id = str(uuid.uuid4())[:8]
    ran_at = datetime.utcnow().isoformat()
    results: List[Dict[str, Any]] = []

    queries = {
        "Q1_latest": lambda: run_query_q1(sensor_id, clock),
        "Q2_7day_window": lambda: run_query_q2(sensor_id, clock),
        "Q3_daily_summary": lambda: run_query_q3(sensor_id, clock),
    }

    conditions = ["C1_no_index", "C2_index_no_cache", "C3_index_cache_miss", "C4_index_cache_hit"]
    if TIMESERIES_ENABLED and get_readings_ts_col().count_documents({}, limit=1) > 0:
        conditions.append("C5_mongo_timeseries")

    r = get_redis()

    for cond in conditions:
        # Condition setup
        if cond == "C1_no_index":
            drop_indexes()
        else:
            create_indexes()

        target_col = get_readings_ts_col() if cond == "C5_mongo_timeseries" else get_readings_col()
        cond_queries = {
            "Q1_latest": lambda c=target_col: run_query_q1(sensor_id, clock, col=c),
            "Q2_7day_window": lambda c=target_col: run_query_q2(sensor_id, clock, col=c),
            "Q3_daily_summary": lambda c=target_col: run_query_q3(sensor_id, clock, col=c),
        }

        for q_name, q_func in cond_queries.items():
            # Warm-up (5 runs discarded)
            for _ in range(5):
                q_func()

            timings: List[float] = []

            for i in range(iterations):
                if cond == "C3_index_cache_miss":
                    # Flush cache key before query to force miss
                    if r is not None:
                        try:
                            r.delete(f"bench:{q_name}:{i}")
                        except Exception:
                            pass

                t0 = time.perf_counter()

                if cond in ["C3_index_cache_miss", "C4_index_cache_hit"]:
                    cache_key = f"bench:{q_name}:{0 if cond == 'C4_index_cache_hit' else i}"
                    cached(cache_key, ttl=300, loader=q_func)
                else:
                    q_func()

                t1 = time.perf_counter()
                timings.append((t1 - t0) * 1000.0)  # Convert to milliseconds

            mean_ms = float(np.mean(timings))
            median_ms = float(np.median(timings))
            p95_ms = float(np.percentile(timings, 95))

            row = {
                "run_id": run_id,
                "ran_at": ran_at,
                "dataset_rows": dataset_rows,
                "query": q_name,
                "condition": cond,
                "iterations": iterations,
                "mean_ms": round(mean_ms, 3),
                "median_ms": round(median_ms, 3),
                "p95_ms": round(p95_ms, 3),
            }
            results.append(row)

    # Ensure indexes restored after benchmark
    create_indexes()

    # Optional Apache Cassandra comparison if CASSANDRA_ENABLED=true and node is reachable
    try:
        from app.cassandra_bench import run_cassandra_benchmark
        results.extend(run_cassandra_benchmark(iterations=iterations, sensor_id=sensor_id, run_id=run_id, ran_at=ran_at))
    except Exception:
        pass

    # Save results to MongoDB
    if results:
        try:
            get_benchmarks_col().insert_many(results, ordered=False)
        except Exception:
            pass

    return results


if __name__ == "__main__":
    import argparse
    import pandas as pd
    parser = argparse.ArgumentParser(description="Run Thrumsense latency benchmark suite.")
    parser.add_argument("--iterations", type=int, default=50, help="Measured iterations per condition")
    parser.add_argument("--sensor", type=str, default="PT08.S1(CO)", help="Sensor ID to benchmark")
    args = parser.parse_args()
    res = run_benchmark_suite(iterations=args.iterations, sensor_id=args.sensor)
    df = pd.DataFrame(res)
    print(df[["query", "condition", "mean_ms", "median_ms", "p95_ms"]].to_string(index=False))
