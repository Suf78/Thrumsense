import os
from pathlib import Path
from typing import Any, Dict
from dotenv import load_dotenv
import yaml

# Base project path
BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env file
load_dotenv(dotenv_path=BASE_DIR / ".env")

# Database & Cache settings
MONGO_URI: str = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB: str = os.getenv("MONGO_DB", "thrumsense")
REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
CACHE_TTL_SECONDS: int = int(os.getenv("CACHE_TTL_SECONDS", "60"))

# Replay settings
REPLAY_IN_PROCESS: bool = os.getenv("REPLAY_IN_PROCESS", "true").lower() == "true"
REPLAY_SPEED: int = int(os.getenv("REPLAY_SPEED", "1"))

# Dataset settings
DATA_PATH: Path = BASE_DIR / os.getenv("DATA_PATH", "data/AirQualityUCI.csv")

# Benchmark settings
BENCHMARK_N: int = int(os.getenv("BENCHMARK_N", "50"))
BENCHMARK_SCALED: bool = os.getenv("BENCHMARK_SCALED", "false").lower() == "true"

# App & Logging settings
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
DASH_HOST: str = os.getenv("DASH_HOST", "127.0.0.1")
DASH_PORT: int = int(os.getenv("DASH_PORT", "8050"))
DASH_DEBUG: bool = os.getenv("DASH_DEBUG", "false").lower() == "true"

# Email (SMTP) & Telegram alert settings
EMAIL_ENABLED: bool = os.getenv("EMAIL_ENABLED", "false").lower() == "true"
SMTP_HOST: str = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
SMTP_USE_TLS: bool = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
SMTP_USER: str = os.getenv("SMTP_USER", "")
SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
EMAIL_FROM: str = os.getenv("EMAIL_FROM", SMTP_USER)
EMAIL_TO: str = os.getenv("EMAIL_TO", "")
NOTIFY_MIN_SEVERITY: str = os.getenv("NOTIFY_MIN_SEVERITY", "warning").lower()
NOTIFY_COOLDOWN_SECONDS: int = int(os.getenv("NOTIFY_COOLDOWN_SECONDS", "300"))

TELEGRAM_ENABLED: bool = os.getenv("TELEGRAM_ENABLED", "false").lower() == "true"
TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")

# ML detector & MongoDB native time-series settings
ML_ENABLED: bool = os.getenv("ML_ENABLED", "true").lower() == "true"
ML_CONTAMINATION: float = float(os.getenv("ML_CONTAMINATION", "0.02"))
TIMESERIES_ENABLED: bool = os.getenv("TIMESERIES_ENABLED", "true").lower() == "true"

# MQTT settings
MQTT_ENABLED: bool = os.getenv("MQTT_ENABLED", "false").lower() == "true"
MQTT_BROKER_HOST: str = os.getenv("MQTT_BROKER_HOST", "localhost")
MQTT_BROKER_PORT: int = int(os.getenv("MQTT_BROKER_PORT", "1883"))
MQTT_TOPIC_PREFIX: str = os.getenv("MQTT_TOPIC_PREFIX", "thrumsense/sensors")

# Cassandra settings
CASSANDRA_ENABLED: bool = os.getenv("CASSANDRA_ENABLED", "false").lower() == "true"
CASSANDRA_HOSTS: list[str] = [h.strip() for h in os.getenv("CASSANDRA_HOSTS", "127.0.0.1").split(",") if h.strip()]
CASSANDRA_KEYSPACE: str = os.getenv("CASSANDRA_KEYSPACE", "thrumsense")

# Authentication settings
AUTH_ENABLED: bool = os.getenv("AUTH_ENABLED", "false").lower() == "true"
AUTH_USERNAME: str = os.getenv("AUTH_USERNAME", "admin")
AUTH_PASSWORD: str = os.getenv("AUTH_PASSWORD", "thrumsense")
AUTH_SECRET_KEY: str = os.getenv("AUTH_SECRET_KEY", "thrumsense-dev-secret-key")

# Load thresholds config
THRESHOLDS_FILE = BASE_DIR / "config" / "thresholds.yaml"

def load_thresholds() -> Dict[str, Any]:
    """Load configuration from config/thresholds.yaml."""
    if THRESHOLDS_FILE.exists():
        with open(THRESHOLDS_FILE, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {
        "defaults": {"method": "percentile", "low_pct": 1.0, "high_pct": 99.0},
        "adaptive": {"window_hours": 24, "z_limit": 3.5},
        "fault": {"dropout_hours": 3, "flatline_hours": 4},
        "health": {
            "missing_weight": 40.0,
            "alert_weight": 40.0,
            "flatline_penalty": 20.0,
            "alert_ratio_k": 10.0,
        },
        "overrides": {},
    }

THRESHOLDS: Dict[str, Any] = load_thresholds()
