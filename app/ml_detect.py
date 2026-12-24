import logging
from typing import Any, Dict, List, Optional
import numpy as np
from sklearn.ensemble import IsolationForest

from app.config import ML_ENABLED, ML_CONTAMINATION
from app.db import get_readings_col

logger = logging.getLogger(__name__)

# In-memory fitted IsolationForest models keyed by sensor_id
_MODELS: Dict[str, IsolationForest] = {}


def fit_sensor_model(sensor_id: str, values: List[float], contamination: float = ML_CONTAMINATION) -> Optional[IsolationForest]:
    """Fit an unsupervised IsolationForest model on non-null readings for a sensor."""
    clean = [float(v) for v in values if v is not None and not np.isnan(v)]
    if len(clean) < 30:
        return None
    X = np.array(clean, dtype=float).reshape(-1, 1)
    model = IsolationForest(
        contamination=min(0.49, max(0.001, float(contamination))),
        n_estimators=100,
        random_state=42,
    )
    model.fit(X)
    _MODELS[sensor_id] = model
    return model


def _ensure_model(sensor_id: str) -> Optional[IsolationForest]:
    """Lazily fit model from MongoDB readings if not already in memory."""
    if sensor_id in _MODELS:
        return _MODELS[sensor_id]
    try:
        docs = get_readings_col().find(
            {"sensor_id": sensor_id, "value": {"$ne": None}},
            {"value": 1, "_id": 0},
        ).limit(5000)
        vals = [d["value"] for d in docs if d.get("value") is not None]
        return fit_sensor_model(sensor_id, vals)
    except Exception as e:
        logger.debug("Could not fit ML model for %s: %s", sensor_id, e)
        return None


def check_ml_anomaly(sensor_id: str, value: Optional[float]) -> Optional[Dict[str, Any]]:
    """
    Score a single reading with IsolationForest.
    Returns an alert dict if flagged as an outlier (-1), else None.
    """
    if not ML_ENABLED or value is None or np.isnan(value):
        return None

    model = _ensure_model(sensor_id)
    if model is None:
        return None

    x = np.array([[float(value)]], dtype=float)
    pred = int(model.predict(x)[0])
    if pred == -1:
        score = float(model.decision_function(x)[0])
        return {
            "type": "ML_ISOLATION_FOREST",
            "rule": f"Isolation Forest outlier (score={score:.3f})",
            "value": float(value),
            "expected_low": None,
            "expected_high": None,
            "explanation": f"{sensor_id} reading {value:.2f} flagged by Isolation Forest (decision score {score:+.3f})",
        }
    return None
