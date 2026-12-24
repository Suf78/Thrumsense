import json
import logging
import smtplib
import time
import urllib.request
from email.message import EmailMessage
from typing import Any, Dict, List, Optional, Tuple

from app.config import (
    EMAIL_ENABLED,
    SMTP_HOST,
    SMTP_PORT,
    SMTP_USE_TLS,
    SMTP_USER,
    SMTP_PASSWORD,
    EMAIL_FROM,
    EMAIL_TO,
    NOTIFY_MIN_SEVERITY,
    NOTIFY_COOLDOWN_SECONDS,
    TELEGRAM_ENABLED,
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
)

logger = logging.getLogger(__name__)

_SEVERITY_RANK = {"info": 1, "warning": 2, "critical": 3}
_LAST_SENT: Dict[Tuple[str, str], float] = {}


def should_notify(alert: Dict[str, Any], now_ts: Optional[float] = None) -> bool:
    """Check severity threshold and per-(sensor_id, type) cooldown."""
    sev = str(alert.get("severity", "info")).lower()
    min_rank = _SEVERITY_RANK.get(NOTIFY_MIN_SEVERITY, 2)
    if _SEVERITY_RANK.get(sev, 1) < min_rank:
        return False

    now = now_ts if now_ts is not None else time.time()
    key = (str(alert.get("sensor_id", "")), str(alert.get("type", "")))
    last = _LAST_SENT.get(key)
    if last is not None and (now - last) < NOTIFY_COOLDOWN_SECONDS:
        return False

    _LAST_SENT[key] = now
    return True


def build_email_message(alert: Dict[str, Any]) -> EmailMessage:
    """Construct an EmailMessage for a Thrumsense alert."""
    msg = EmailMessage()
    sev = str(alert.get("severity", "info")).upper()
    sensor = alert.get("sensor_id", "unknown")
    atype = alert.get("type", "ANOMALY")
    msg["Subject"] = f"[Thrumsense {sev}] {sensor} — {atype}"
    msg["From"] = EMAIL_FROM or SMTP_USER
    msg["To"] = EMAIL_TO

    body = (
        f"Thrumsense IoT Alert Notification\n"
        f"{'=' * 40}\n"
        f"Sensor:      {sensor}\n"
        f"Severity:    {sev}\n"
        f"Type:        {atype}\n"
        f"Timestamp:   {alert.get('timestamp')}\n"
        f"Value:       {alert.get('value')}\n"
        f"Rule:        {alert.get('rule')}\n"
        f"Explanation: {alert.get('explanation')}\n"
    )
    msg.set_content(body)
    return msg


def send_email_alert(alert: Dict[str, Any]) -> bool:
    """Send an alert email via SMTP. Returns True if sent, False if skipped/failed."""
    if not EMAIL_ENABLED:
        return False
    if not (SMTP_HOST and SMTP_USER and SMTP_PASSWORD and EMAIL_TO):
        logger.warning("EMAIL_ENABLED=true but SMTP credentials or EMAIL_TO are missing; skipping send.")
        return False

    msg = build_email_message(alert)
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
            if SMTP_USE_TLS:
                server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)
        logger.info("Sent email alert for %s (%s)", alert.get("sensor_id"), alert.get("type"))
        return True
    except Exception as e:
        logger.error("Failed to send email alert: %s", e)
        return False


def send_telegram_alert(alert: Dict[str, Any]) -> bool:
    """Send an alert summary via Telegram Bot API."""
    if not TELEGRAM_ENABLED:
        return False
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        logger.warning("TELEGRAM_ENABLED=true but bot token or chat ID is missing; skipping send.")
        return False

    sev = str(alert.get("severity", "info")).upper()
    text = (
        f"*[Thrumsense {sev}]* `{alert.get('sensor_id')}`\n"
        f"Type: `{alert.get('type')}`\n"
        f"{alert.get('explanation')}\n"
        f"Time: `{alert.get('timestamp')}`"
    )
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = json.dumps({"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "Markdown"}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return 200 <= resp.status < 300
    except Exception as e:
        logger.error("Failed to send Telegram alert: %s", e)
        return False


def dispatch_alerts(alerts: List[Dict[str, Any]]) -> int:
    """Filter alerts by severity/cooldown and dispatch to enabled notification channels."""
    sent_count = 0
    for alert in alerts:
        if not should_notify(alert):
            continue
        if send_email_alert(alert):
            sent_count += 1
        if send_telegram_alert(alert):
            sent_count += 1
    return sent_count
