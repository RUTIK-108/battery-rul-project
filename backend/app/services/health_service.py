"""Turns a new RUL prediction (+ optional temperature) into lifecycle decisions.

Shared by the MQTT telemetry pipeline and the HTTP prediction endpoint, so both
paths behave identically.

Decision rules (all thresholds come from Settings):
  1. temperature > fault_temperature_c        -> FAULT_DETECTED, P1 task
  2. RUL <= maintenance_rul_threshold_cycles  -> RUL_BELOW_THRESHOLD, P2/P3 task
  3. RUL >  threshold while AVAILABLE         -> RUL_ABOVE_THRESHOLD (back to HEALTHY)
While UNDER_MAINTENANCE or FAULT, predictions are stored but do not change state.
"""
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utcnow
from app.ml.predictor import PredictionResult
from app.models import Battery, RULPrediction
from app.scheduling.task_states import Severity
from app.services.events import record_event
from app.services.lifecycle import try_transition
from app.services.maintenance_service import classify_for_rul, ensure_open_task, maybe_auto_assign
from app.state_machine.machine import evaluate_rul
from app.state_machine.states import BatteryEvent, BatteryState


def apply_prediction(
    db: Session,
    battery: Battery,
    result: PredictionResult,
    cycle_index: float,
    temperature_c: float | None = None,
    telemetry_id: int | None = None,
) -> RULPrediction:
    settings = get_settings()
    rul = result.predicted_rul_cycles
    battery.latest_rul_cycles = rul
    battery.latest_prediction_at = utcnow()

    task_needed = False

    # 1) Fault detection (temperature is simulated in this project; see README)
    if temperature_c is not None and temperature_c > settings.fault_temperature_c:
        record_event(
            db, "OVER_TEMPERATURE", "CRITICAL",
            f"{battery.battery_id}: {temperature_c:.1f} °C exceeds fault limit {settings.fault_temperature_c:.0f} °C",
            vehicle_id=battery.vehicle_id, battery_id=battery.battery_id,
            details={"temperature_c": temperature_c},
        )
        try_transition(db, battery, BatteryEvent.FAULT_DETECTED, f"over-temperature {temperature_c:.1f} °C")
        if battery.state != BatteryState.UNDER_MAINTENANCE:
            ensure_open_task(db, battery, Severity.FAULT, rul, f"Over-temperature {temperature_c:.1f} °C")
            task_needed = True

    # 2) RUL evaluation
    event = evaluate_rul(rul, settings.maintenance_rul_threshold_cycles)
    if event == BatteryEvent.RUL_BELOW_THRESHOLD:
        try_transition(db, battery, event, f"predicted RUL {rul:.0f} cycles <= {settings.maintenance_rul_threshold_cycles:.0f}")
        if battery.state in (BatteryState.MAINTENANCE_REQUIRED, BatteryState.FAULT):
            ensure_open_task(db, battery, classify_for_rul(rul), rul, f"Predicted RUL {rul:.0f} cycles")
            task_needed = True
    else:
        try_transition(db, battery, event, f"predicted RUL {rul:.0f} cycles after maintenance")

    if result.warnings:
        record_event(
            db, "PREDICTION_WARNING", "INFO",
            f"{battery.battery_id}: " + "; ".join(result.warnings)[:400],
            vehicle_id=battery.vehicle_id, battery_id=battery.battery_id,
        )

    prediction = RULPrediction(
        battery_id=battery.battery_id,
        vehicle_id=battery.vehicle_id,
        telemetry_id=telemetry_id,
        cycle_index=cycle_index,
        predicted_rul_cycles=rul,
        raw_model_output=result.raw_model_output,
        model_version=result.model_version,
        warnings=list(result.warnings) or None,
        battery_state=battery.state,
    )
    db.add(prediction)
    db.flush()

    if task_needed:
        maybe_auto_assign(db)
    return prediction
