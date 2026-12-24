"""MQTT telemetry processor — a separate process from the API.

Run:  python -m app.mqtt.processor      (from backend/)

Subscribes to:
    ev/+/telemetry   one message per completed charge/discharge cycle
    ev/+/heartbeat   "I'm alive" every few seconds

Reliability choices:
* QoS 1 ("at least once") + clean_session=False with a fixed client id: if this
  process restarts, the broker keeps queued messages for it. Duplicates that this
  can cause are dropped by the unique message_id in the database.
* Automatic reconnect with exponential back-off (1 s .. 30 s); subscriptions are
  renewed in on_connect so they survive reconnects.
* A background thread marks vehicles STALE when they stop reporting.
"""
import json
import logging
import signal
import threading
import time

import paho.mqtt.client as mqtt
from pydantic import ValidationError

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database.session import SessionLocal
from app.ml.predictor import RULPredictor, get_predictor
from app.schemas.telemetry import HeartbeatMessage, TelemetryMessage
from app.services.commands import CommandPublisher
from app.services.connectivity import detect_stale_vehicles
from app.services.errors import ConflictError, NotFoundError
from app.services.events import record_event
from app.services.telemetry_service import ingest_heartbeat, ingest_telemetry

logger = logging.getLogger("mqtt.processor")

TELEMETRY_TOPIC = "ev/+/telemetry"
HEARTBEAT_TOPIC = "ev/+/heartbeat"


def topic_vehicle_id(topic: str) -> str:
    """'ev/101/telemetry' -> 'EV-101'"""
    return f"EV-{topic.split('/')[1]}"


class TelemetryProcessor:
    def __init__(self, predictor: RULPredictor, session_factory=SessionLocal,
                 publisher: CommandPublisher | None = None) -> None:
        self.predictor = predictor
        self.session_factory = session_factory
        self.publisher = publisher
        self.stats = {"stored": 0, "duplicate": 0, "invalid": 0, "rejected": 0, "heartbeat": 0}

    # Pure function of (topic, payload) so tests can call it without a broker.
    def handle(self, topic: str, payload: bytes) -> str:
        kind = topic.rsplit("/", 1)[-1]
        with self.session_factory() as db:
            try:
                data = json.loads(payload)
                if data.get("vehicle_id") != topic_vehicle_id(topic):
                    raise ValueError(f"vehicle_id {data.get('vehicle_id')!r} does not match topic {topic}")
                if kind == "heartbeat":
                    ingest_heartbeat(db, HeartbeatMessage.model_validate(data))
                    outcome = "heartbeat"
                else:
                    outcome = ingest_telemetry(db, TelemetryMessage.model_validate(data), self.predictor,
                                               self.publisher).status
            except (json.JSONDecodeError, UnicodeDecodeError, ValidationError, ValueError, AttributeError) as exc:
                db.rollback()
                outcome = "invalid"
                detail = exc.errors()[:3] if isinstance(exc, ValidationError) else str(exc)
                logger.warning("Invalid message on %s: %s", topic, detail)
                # Not linked to the vehicle row: the sender may not be a registered vehicle.
                record_event(db, "INVALID_TELEMETRY", "WARNING",
                             f"Rejected malformed message on {topic}",
                             details={"error": json.loads(json.dumps(detail, default=str)), "topic": topic})
                db.commit()
            except (NotFoundError, ConflictError) as exc:
                db.rollback()
                outcome = "rejected"
                logger.warning("Rejected message on %s: %s", topic, exc)
        self.stats[outcome] = self.stats.get(outcome, 0) + 1
        return outcome


def run() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    processor = TelemetryProcessor(get_predictor())
    stop = threading.Event()

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=settings.mqtt_client_id,
        clean_session=False,
    )
    client.reconnect_delay_set(min_delay=1, max_delay=30)

    def on_connect(c, _userdata, _flags, reason_code, _props):
        if reason_code.is_failure:
            logger.error("MQTT connect failed: %s", reason_code)
            return
        c.subscribe([(TELEMETRY_TOPIC, 1), (HEARTBEAT_TOPIC, 1)])
        logger.info("Connected to MQTT %s:%s, subscribed to %s and %s",
                    settings.mqtt_host, settings.mqtt_port, TELEMETRY_TOPIC, HEARTBEAT_TOPIC)

    def on_disconnect(_c, _userdata, _flags, reason_code, _props):
        logger.warning("MQTT disconnected (%s); reconnecting automatically", reason_code)

    def on_message(_c, _userdata, msg):
        try:
            processor.handle(msg.topic, msg.payload)
        except Exception:  # never let one bad message kill the network loop
            logger.exception("Unexpected error processing %s", msg.topic)

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message

    def stale_watcher():
        while not stop.wait(settings.stale_check_interval_seconds):
            try:
                with SessionLocal() as db:
                    detect_stale_vehicles(db, settings.stale_after_seconds)
            except Exception:
                logger.exception("Stale check failed")

    def stats_logger():
        while not stop.wait(60):
            logger.info("Processed in total: %s", processor.stats)

    threading.Thread(target=stale_watcher, daemon=True).start()
    threading.Thread(target=stats_logger, daemon=True).start()

    def shutdown(*_):
        logger.info("Shutting down")
        stop.set()
        client.disconnect()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    while not stop.is_set():
        try:
            client.connect(settings.mqtt_host, settings.mqtt_port, keepalive=30)
            break
        except OSError as exc:
            logger.warning("Broker not reachable (%s); retrying in 3 s", exc)
            time.sleep(3)
    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    run()
