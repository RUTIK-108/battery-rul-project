"""Applies state-machine transitions to a Battery row and records history.

The rules live in app/state_machine/machine.py; this module only persists them
and keeps the vehicle's operational status in sync with its battery.
"""
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models import Battery, BatteryStateHistory
from app.services.events import record_event
from app.state_machine.machine import Transition, apply_event, can_apply
from app.state_machine.states import BatteryEvent, BatteryState

VEHICLE_STATUS_FOR_STATE = {
    BatteryState.FAULT: "OUT_OF_SERVICE",
    BatteryState.UNDER_MAINTENANCE: "IN_MAINTENANCE",
}

EVENT_SEVERITY = {
    BatteryState.FAULT: "CRITICAL",
    BatteryState.MAINTENANCE_REQUIRED: "WARNING",
}


def transition_battery(db: Session, battery: Battery, event: BatteryEvent, reason: str) -> Transition:
    """Apply `event`; raises InvalidTransitionError if not allowed."""
    transition = apply_event(BatteryState(battery.state), event)
    battery.state = transition.to_state
    battery.state_updated_at = utcnow()
    db.add(BatteryStateHistory(
        battery_id=battery.battery_id,
        from_state=transition.from_state,
        to_state=transition.to_state,
        event=event,
        reason=reason[:255],
    ))
    if battery.vehicle is not None:
        battery.vehicle.operational_status = VEHICLE_STATUS_FOR_STATE.get(transition.to_state, "ACTIVE")
    record_event(
        db, "BATTERY_STATE_CHANGED", EVENT_SEVERITY.get(transition.to_state, "INFO"),
        f"{battery.battery_id}: {transition.from_state} -> {transition.to_state} ({reason})",
        vehicle_id=battery.vehicle_id, battery_id=battery.battery_id,
        details={"event": str(event)},
    )
    return transition


def try_transition(db: Session, battery: Battery, event: BatteryEvent, reason: str) -> Transition | None:
    """Apply `event` only if allowed in the current state (used by automatic pipelines)."""
    if can_apply(BatteryState(battery.state), event):
        return transition_battery(db, battery, event, reason)
    return None


def record_initial_state(db: Session, battery: Battery) -> None:
    db.add(BatteryStateHistory(
        battery_id=battery.battery_id, from_state=None, to_state=battery.state,
        event="REGISTERED", reason="Battery registered",
    ))
