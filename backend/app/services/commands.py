"""Commands sent from the backend to vehicles over MQTT (topic ev/<n>/commands).

Used to tell a vehicle that maintenance has started (pause telemetry) or
completed (battery serviced, resume telemetry). Commands are queued on the DB
session and published only AFTER the transaction commits, so a vehicle is never
told about a change that was rolled back.
"""
import json
import logging
from typing import Protocol

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utcnow

logger = logging.getLogger(__name__)


def command_topic(vehicle_id: str) -> str:
    return f"ev/{vehicle_id.split('-', 1)[1]}/commands"


class CommandPublisher(Protocol):
    def publish(self, vehicle_id: str, command: dict) -> None: ...


class MqttCommandPublisher:
    def __init__(self, host: str, port: int) -> None:
        self.host, self.port = host, port

    def publish(self, vehicle_id: str, command: dict) -> None:
        import paho.mqtt.publish as publish  # imported lazily: tests never need a broker

        publish.single(
            command_topic(vehicle_id),
            json.dumps(command),
            qos=1,
            hostname=self.host,
            port=self.port,
            keepalive=10,
        )


class NullCommandPublisher:
    """Used when MQTT is disabled. Keeps a list so tests can inspect what was sent."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, dict]] = []

    def publish(self, vehicle_id: str, command: dict) -> None:
        self.sent.append((vehicle_id, command))


_publisher: CommandPublisher | None = None


def get_command_publisher() -> CommandPublisher:
    global _publisher
    if _publisher is None:
        s = get_settings()
        _publisher = MqttCommandPublisher(s.mqtt_host, s.mqtt_port) if s.mqtt_enabled else NullCommandPublisher()
    return _publisher


def queue_command(db: Session, vehicle_id: str | None, command: str, **data) -> None:
    if vehicle_id:
        payload = {"command": command, "issued_at": utcnow().isoformat(), **data}
        db.info.setdefault("pending_commands", []).append((vehicle_id, payload))


def commit_and_dispatch(db: Session, publisher: CommandPublisher | None = None) -> None:
    """Commit the transaction, then deliver any queued vehicle commands."""
    db.commit()
    pending = db.info.pop("pending_commands", [])
    if not pending:
        return
    publisher = publisher or get_command_publisher()
    from app.services.events import record_event

    for vehicle_id, payload in pending:
        try:
            publisher.publish(vehicle_id, payload)
            logger.info("Command %s sent to %s", payload["command"], vehicle_id)
        except Exception as exc:  # broker down: the state change stands, but we alert
            record_event(
                db, "COMMAND_DELIVERY_FAILED", "WARNING",
                f"Could not send '{payload['command']}' to {vehicle_id}: {exc}",
                vehicle_id=vehicle_id,
            )
            db.commit()
