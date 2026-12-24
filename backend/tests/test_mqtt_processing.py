"""Integration tests: MQTT message processing (broker mocked out; handler called directly)."""
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.models import BatteryTelemetry, SystemEvent, Vehicle
from app.mqtt.processor import TelemetryProcessor, topic_vehicle_id
from app.services.connectivity import detect_stale_vehicles


@pytest.fixture
def processor(fleet, session_factory, predictor, publisher):
    return TelemetryProcessor(predictor, session_factory=session_factory, publisher=publisher)


def telemetry(features, vehicle_id="EV-101", **extra) -> bytes:
    return json.dumps({
        "message_id": str(uuid.uuid4()),
        "vehicle_id": vehicle_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": "simulated",
        "sequence": 1,
        "cycle_features": features,
        "temperature_c": 30.0,
    } | extra).encode()


def count(db, model, *where):
    return db.scalar(select(func.count()).select_from(model).where(*where))


def test_topic_parsing():
    assert topic_vehicle_id("ev/101/telemetry") == "EV-101"


def test_valid_message_is_stored_and_predicted(processor, db, valid_features):
    assert processor.handle("ev/101/telemetry", telemetry(valid_features)) == "stored"
    assert count(db, BatteryTelemetry) == 1
    vehicle = db.get(Vehicle, "EV-101")
    db.refresh(vehicle)
    assert vehicle.connectivity_status == "ONLINE"
    assert vehicle.battery.latest_rul_cycles == pytest.approx(1112, abs=15)


def test_duplicate_message_is_ignored(processor, db, valid_features):
    payload = telemetry(valid_features)
    assert processor.handle("ev/101/telemetry", payload) == "stored"
    assert processor.handle("ev/101/telemetry", payload) == "duplicate"   # QoS 1 redelivery
    assert count(db, BatteryTelemetry) == 1


@pytest.mark.parametrize("payload", [
    b"not json",
    b'{"vehicle_id": "EV-101"}',                                            # missing fields
])
def test_malformed_messages_are_rejected_and_logged(processor, db, payload):
    assert processor.handle("ev/101/telemetry", payload) == "invalid"
    assert count(db, SystemEvent, SystemEvent.event_type == "INVALID_TELEMETRY") == 1
    assert count(db, BatteryTelemetry) == 0


def test_invalid_feature_value_is_rejected(processor, db, valid_features):
    valid_features["cycle_index"] = -3
    assert processor.handle("ev/101/telemetry", telemetry(valid_features)) == "invalid"


def test_topic_and_payload_vehicle_must_match(processor, valid_features):
    assert processor.handle("ev/102/telemetry", telemetry(valid_features, vehicle_id="EV-101")) == "invalid"


def test_unregistered_vehicle_is_rejected(processor, db, valid_features):
    assert processor.handle("ev/999/telemetry", telemetry(valid_features, vehicle_id="EV-999")) == "rejected"
    assert count(db, SystemEvent, SystemEvent.event_type == "UNKNOWN_VEHICLE") == 1


def test_heartbeat_and_stale_detection(processor, db):
    hb = json.dumps({"vehicle_id": "EV-101", "timestamp": datetime.now(timezone.utc).isoformat()}).encode()
    assert processor.handle("ev/101/heartbeat", hb) == "heartbeat"

    vehicle = db.get(Vehicle, "EV-101")
    db.refresh(vehicle)
    assert vehicle.connectivity_status == "ONLINE"

    # Pretend the last message was 2 minutes ago.
    vehicle.last_seen_at = datetime.now(timezone.utc) - timedelta(minutes=2)
    db.commit()
    assert detect_stale_vehicles(db, stale_after_seconds=30) == ["EV-101"]
    assert detect_stale_vehicles(db, stale_after_seconds=30) == []   # only one event per outage
    assert count(db, SystemEvent, SystemEvent.event_type == "COMMUNICATION_LOST") == 1

    processor.handle("ev/101/heartbeat", hb)
    db.refresh(vehicle)
    assert vehicle.connectivity_status == "ONLINE"
    assert count(db, SystemEvent, SystemEvent.event_type == "COMMUNICATION_RESTORED") == 1


def test_end_of_life_telemetry_triggers_maintenance(processor, db, end_of_life_features):
    processor.handle("ev/101/telemetry", telemetry(end_of_life_features))
    vehicle = db.get(Vehicle, "EV-101")
    db.refresh(vehicle.battery)
    assert vehicle.battery.state == "MAINTENANCE_REQUIRED"
