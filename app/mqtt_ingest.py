import argparse
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import paho.mqtt.client as mqtt

from app.config import (
    DATA_PATH,
    MQTT_BROKER_HOST,
    MQTT_BROKER_PORT,
    MQTT_TOPIC_PREFIX,
    REPLAY_SPEED,
    TIMESERIES_ENABLED,
)
from app.cache import get_redis
from app.db import ensure_timeseries_collection, get_alerts_col, get_readings_col
from app.detect import evaluate_reading
from app.ingest import VARIABLES_META, clean_and_prepare_df
from app.notify import dispatch_alerts

logger = logging.getLogger(__name__)

# Per-sensor rolling state for live MQTT ingestion
_MQTT_STATE: Dict[str, Dict[str, Any]] = {}


def normalize_mqtt_payload(raw_payload: str) -> Optional[Dict[str, Any]]:
    """Parse JSON MQTT payload and convert -200 sentinel values to None."""
    try:
        data = json.loads(raw_payload)
        sensor_id = str(data["sensor_id"])
        ts_raw = data["timestamp"]
        ts = datetime.fromisoformat(ts_raw.replace("Z", "+00:00")) if isinstance(ts_raw, str) else ts_raw
        val = data.get("value")
        if val is not None:
            val = float(val)
            if val == -200.0:
                val = None
        meta = VARIABLES_META.get(sensor_id, {"kind": "raw_sensor", "unit": "unknown"})
        return {
            "timestamp": ts,
            "sensor_id": sensor_id,
            "kind": data.get("kind", meta["kind"]),
            "value": val,
            "unit": data.get("unit", meta["unit"]),
            "source": "MQTT Live Stream",
        }
    except Exception as e:
        logger.warning("Invalid MQTT payload (%s): %s", raw_payload, e)
        return None


def process_mqtt_reading(doc: Dict[str, Any]) -> None:
    """Persist reading to MongoDB (and native time-series), evaluate detectors, and update Redis."""
    get_readings_col().insert_one(dict(doc))
    if TIMESERIES_ENABLED:
        try:
            ensure_timeseries_collection().insert_one(dict(doc))
        except Exception:
            pass

    s_id = doc["sensor_id"]
    val = doc.get("value")
    st = _MQTT_STATE.setdefault(s_id, {"window": [], "recent_values": [], "consecutive_nulls": 0})
    if val is None:
        st["consecutive_nulls"] += 1
    else:
        st["consecutive_nulls"] = 0
        st["window"].append(val)
        if len(st["window"]) > 24:
            st["window"].pop(0)
    st["recent_values"].append(val)
    if len(st["recent_values"]) > 10:
        st["recent_values"].pop(0)

    alerts = evaluate_reading(
        reading=doc,
        rolling_window=st["window"],
        consecutive_nulls=st["consecutive_nulls"],
        recent_values=st["recent_values"],
    )
    if alerts:
        get_alerts_col().insert_many(alerts, ordered=False)
        dispatch_alerts(alerts)

    r = get_redis()
    if r is not None:
        try:
            r.set("sim:clock", doc["timestamp"].isoformat())
            r.delete(f"latest:{s_id}")
        except Exception:
            pass


def run_subscriber() -> None:
    """Connect to Mosquitto/MQTT broker and subscribe to sensor topics."""
    topic = f"{MQTT_TOPIC_PREFIX}/#"

    def on_connect(client, userdata, flags, reason_code, properties=None):
        logger.info("Connected to MQTT broker %s:%s (rc=%s), subscribing to %s", MQTT_BROKER_HOST, MQTT_BROKER_PORT, reason_code, topic)
        client.subscribe(topic)

    def on_message(client, userdata, msg):
        doc = normalize_mqtt_payload(msg.payload.decode("utf-8", errors="replace"))
        if doc is not None:
            process_mqtt_reading(doc)

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(MQTT_BROKER_HOST, MQTT_BROKER_PORT, keepalive=60)
    client.loop_forever()


def run_simulator_publisher(csv_path: Path = DATA_PATH, speed: int = REPLAY_SPEED, limit: int = 100) -> None:
    """Publish historical UCI CSV rows over MQTT as a live sensor simulator."""
    df = clean_and_prepare_df(csv_path).head(limit)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect(MQTT_BROKER_HOST, MQTT_BROKER_PORT, keepalive=60)
    client.loop_start()
    delay = 1.0 / max(1, speed)
    try:
        for _, row in df.iterrows():
            ts = row["timestamp"].to_pydatetime().isoformat()
            for sensor_id, meta in VARIABLES_META.items():
                if sensor_id in df.columns:
                    val = None if str(row[sensor_id]) == "nan" else float(row[sensor_id])
                    payload = json.dumps({
                        "timestamp": ts,
                        "sensor_id": sensor_id,
                        "kind": meta["kind"],
                        "value": val,
                        "unit": meta["unit"],
                    })
                    client.publish(f"{MQTT_TOPIC_PREFIX}/{sensor_id}", payload)
            time.sleep(delay)
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description="Thrumsense MQTT Live Ingestion & Simulator")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--subscribe", action="store_true", help="Run live MQTT subscriber")
    group.add_argument("--publish", action="store_true", help="Simulate live sensor stream over MQTT")
    parser.add_argument("--limit", type=int, default=100, help="Max hourly rows to publish in simulator mode")
    args = parser.parse_args()
    if args.subscribe:
        run_subscriber()
    else:
        run_simulator_publisher(limit=args.limit)
