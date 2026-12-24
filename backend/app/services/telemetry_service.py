"""Telemetry ingestion pipeline (used by the MQTT processor and POST /telemetry).

    validate (Pydantic) -> known vehicle? -> duplicate? -> store raw telemetry
      -> update connectivity -> predict RUL -> apply_prediction (state machine, tasks)
      -> commit -> dispatch vehicle commands
"""
import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ml.exceptions import MLError
from app.ml.predictor import RULPredictor
from app.models import BatteryTelemetry, Vehicle
from app.schemas.telemetry import HeartbeatMessage, IngestResult, TelemetryMessage
from app.services.commands import CommandPublisher, commit_and_dispatch
from app.services.connectivity import mark_seen
from app.services.errors import ConflictError, NotFoundError
from app.services.events import record_event
from app.services.health_service import apply_prediction

logger = logging.getLogger(__name__)


def _is_duplicate(db: Session, message_id: str) -> bool:
    return db.scalar(select(BatteryTelemetry.id).where(BatteryTelemetry.message_id == message_id)) is not None


def ingest_telemetry(
    db: Session,
    message: TelemetryMessage,
    predictor: RULPredictor,
    publisher: CommandPublisher | None = None,
) -> IngestResult:
    vehicle = db.get(Vehicle, message.vehicle_id)
    if vehicle is None:
        record_event(db, "UNKNOWN_VEHICLE", "WARNING",
                     f"Telemetry from unregistered vehicle {message.vehicle_id} was rejected")
        db.commit()
        raise NotFoundError(f"Vehicle {message.vehicle_id} is not registered")
    battery = vehicle.battery
    if battery is None:
        raise ConflictError(f"Vehicle {vehicle.vehicle_id} has no battery installed")

    # QoS 1 = "at least once": the same message can arrive twice.
    if _is_duplicate(db, message.message_id):
        logger.debug("Duplicate telemetry %s ignored", message.message_id)
        return IngestResult(status="duplicate")

    features = message.cycle_features.model_dump()
    telemetry = BatteryTelemetry(
        message_id=message.message_id,
        vehicle_id=vehicle.vehicle_id,
        battery_id=battery.battery_id,
        source=message.source,
        sequence=message.sequence,
        recorded_at=message.timestamp,
        temperature_c=message.temperature_c,
        **features,
    )
    db.add(telemetry)
    try:
        db.flush()
    except IntegrityError:
        # Another worker stored the same message_id between our check and insert.
        db.rollback()
        return IngestResult(status="duplicate")

    mark_seen(db, vehicle, telemetry=True)

    prediction = None
    try:
        result = predictor.predict(features)
        prediction = apply_prediction(
            db, battery, result,
            cycle_index=message.cycle_features.cycle_index,
            temperature_c=message.temperature_c,
            telemetry_id=telemetry.id,
        )
    except MLError as exc:
        # Keep the raw telemetry even if prediction fails; raise an alert instead.
        record_event(db, "PREDICTION_FAILED", "WARNING", f"{vehicle.vehicle_id}: {exc}",
                     vehicle_id=vehicle.vehicle_id, battery_id=battery.battery_id)

    commit_and_dispatch(db, publisher)
    return IngestResult(
        status="stored",
        telemetry_id=telemetry.id,
        predicted_rul_cycles=prediction.predicted_rul_cycles if prediction else None,
        battery_state=battery.state,
    )


def ingest_heartbeat(db: Session, message: HeartbeatMessage) -> bool:
    vehicle = db.get(Vehicle, message.vehicle_id)
    if vehicle is None:
        return False
    mark_seen(db, vehicle, telemetry=False)
    db.commit()
    return True
