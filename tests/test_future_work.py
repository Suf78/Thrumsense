from datetime import datetime
from unittest.mock import MagicMock, patch
import numpy as np
from flask import Flask

from app.ml_detect import fit_sensor_model, check_ml_anomaly
from app.notify import build_email_message, should_notify, send_email_alert, _LAST_SENT
from app.mqtt_ingest import normalize_mqtt_payload
from app.auth import init_auth
from app.cassandra_bench import get_cassandra_session


def test_ml_isolation_forest_flags_spike():
    rng = np.random.default_rng(42)
    normal_vals = (1000.0 + rng.normal(0, 10, size=100)).tolist()
    fit_sensor_model("TEST_SENSOR", normal_vals, contamination=0.02)

    assert check_ml_anomaly("TEST_SENSOR", 1002.0) is None
    alert = check_ml_anomaly("TEST_SENSOR", 9999.0)
    assert alert is not None
    assert alert["type"] == "ML_ISOLATION_FOREST"


def test_notify_severity_and_cooldown():
    _LAST_SENT.clear()
    info_alert = {"sensor_id": "T", "type": "THRESHOLD_HIGH", "severity": "info", "explanation": "mild"}
    warn_alert = {"sensor_id": "T", "type": "FLATLINE", "severity": "warning", "explanation": "flat"}

    # Default NOTIFY_MIN_SEVERITY=warning ignores info
    assert should_notify(info_alert, now_ts=1000.0) is False
    # First warning passes, immediate repeat within cooldown is suppressed
    assert should_notify(warn_alert, now_ts=1000.0) is True
    assert should_notify(warn_alert, now_ts=1050.0) is False
    # After cooldown expires, passes again
    assert should_notify(warn_alert, now_ts=1500.0) is True


def test_build_email_message_and_smtp_mock():
    alert = {
        "sensor_id": "CO(GT)",
        "severity": "critical",
        "type": "THRESHOLD_HIGH",
        "timestamp": "2004-03-15T18:00:00",
        "value": 11.9,
        "rule": "Upper bound violation",
        "explanation": "CO(GT) exceeded limit",
    }
    msg = build_email_message(alert)
    assert "[Thrumsense CRITICAL] CO(GT)" in msg["Subject"]
    assert "CO(GT) exceeded limit" in msg.get_content()

    with patch("app.notify.EMAIL_ENABLED", True), \
         patch("app.notify.SMTP_USER", "bot@example.com"), \
         patch("app.notify.SMTP_PASSWORD", "secret"), \
         patch("app.notify.EMAIL_TO", "ops@example.com"), \
         patch("app.notify.smtplib.SMTP") as mock_smtp:
        smtp_inst = MagicMock()
        mock_smtp.return_value.__enter__.return_value = smtp_inst
        assert send_email_alert(alert) is True
        smtp_inst.starttls.assert_called_once()
        smtp_inst.login.assert_called_once_with("bot@example.com", "secret")
        smtp_inst.send_message.assert_called_once()


def test_mqtt_payload_normalization():
    raw_missing = '{"timestamp": "2004-03-10T18:00:00", "sensor_id": "CO(GT)", "value": -200}'
    doc = normalize_mqtt_payload(raw_missing)
    assert doc is not None
    assert doc["value"] is None
    assert doc["sensor_id"] == "CO(GT)"
    assert isinstance(doc["timestamp"], datetime)


def test_auth_gate_enabled_and_disabled():
    app_open = Flask(__name__)
    @app_open.route("/")
    def idx_open():
        return "ok"
    init_auth(app_open, enabled=False)
    assert app_open.test_client().get("/").status_code == 200

    app_locked = Flask(__name__)
    @app_locked.route("/")
    def idx_locked():
        return "ok"
    init_auth(app_locked, enabled=True)
    client = app_locked.test_client()
    # Unauthenticated request redirects to /login
    resp = client.get("/")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]
    # Logging in grants access
    login_resp = client.post("/login", data={"username": "admin", "password": "thrumsense"}, follow_redirects=True)
    assert login_resp.status_code == 200
    assert login_resp.data == b"ok"


def test_cassandra_graceful_offline():
    # With CASSANDRA_ENABLED=false by default, session returns None cleanly
    assert get_cassandra_session() is None


def test_chart_filters_alerts_outside_plotted_range():
    from app.ui.charts import create_timeseries_figure
    series = [
        {"timestamp": "2004-03-14T00:00:00", "value": 2.0},
        {"timestamp": "2004-03-15T00:00:00", "value": 7.5},
    ]
    alerts = [
        {"sensor_id": "CO(GT)", "timestamp": "2004-03-11T00:00:00", "value": 7.0, "type": "THRESHOLD_HIGH", "explanation": "old"},
        {"sensor_id": "CO(GT)", "timestamp": "2004-03-14T12:00:00", "value": 7.2, "type": "THRESHOLD_HIGH", "explanation": "in-range"},
    ]
    fig = create_timeseries_figure(series, "CO(GT)", {"low": 0.2, "high": 6.8}, alerts, theme="dark")
    anomaly_traces = [tr for tr in fig.data if tr.name == "Anomaly"]
    assert len(anomaly_traces) == 1
    assert len(anomaly_traces[0].x) == 1


def test_replay_step_rebuilds_empty_state():
    from app.replay import ReplayEngine
    eng = ReplayEngine.__new__(ReplayEngine)
    import threading
    eng._running = False
    eng._speed = 1
    eng._thread = None
    eng._lock = threading.Lock()
    eng._state = {}

    with patch.object(eng, "get_clock", return_value=datetime(2004, 3, 15, 0, 0)), \
         patch.object(eng, "_rebuild_rolling_state") as mock_rebuild, \
         patch.object(eng, "pause"), \
         patch("app.replay.get_readings_col") as mock_col:
        mock_col.return_value.find.return_value = []
        eng.step()
        mock_rebuild.assert_called_once_with(datetime(2004, 3, 15, 0, 0))
