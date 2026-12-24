"""Write alerts / audit entries to the system_events table."""
import logging

from sqlalchemy.orm import Session

from app.models import SystemEvent

logger = logging.getLogger("events")

_LOG_LEVEL = {"INFO": logging.INFO, "WARNING": logging.WARNING, "CRITICAL": logging.ERROR}


def record_event(
    db: Session,
    event_type: str,
    severity: str,
    message: str,
    vehicle_id: str | None = None,
    battery_id: str | None = None,
    details: dict | None = None,
) -> SystemEvent:
    event = SystemEvent(
        event_type=event_type,
        severity=severity,
        message=message,
        vehicle_id=vehicle_id,
        battery_id=battery_id,
        details=details,
    )
    db.add(event)
    logger.log(_LOG_LEVEL.get(severity, logging.INFO), "[%s] %s", event_type, message)
    return event
