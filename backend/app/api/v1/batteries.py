from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.deps import DB, Paging
from app.core.config import get_settings
from app.models import Battery, BatteryStateHistory, BatteryTelemetry, RULPrediction
from app.schemas.battery import BatteryHealth, BatteryHistory, HistoryPoint, PredictionOut, StateHistoryOut, Thresholds
from app.schemas.common import Page
from app.schemas.fleet import BatteryOut
from app.services import fleet_service
from app.services.maintenance_service import open_task_for_battery
from app.state_machine.machine import allowed_events
from app.state_machine.states import BatteryState

router = APIRouter(prefix="/batteries", tags=["Batteries"])


@router.get("", response_model=Page[BatteryOut])
def list_batteries(db: DB, page: Paging, state: BatteryState | None = None):
    query = select(Battery)
    if state:
        query = query.where(Battery.state == state)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(query.order_by(Battery.battery_id).limit(page.limit).offset(page.offset)).all()
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)


@router.get("/{battery_id}/health", response_model=BatteryHealth)
def battery_health(battery_id: str, db: DB):
    s = get_settings()
    b = fleet_service.get_battery(db, battery_id)
    latest = db.scalar(
        select(BatteryTelemetry).where(BatteryTelemetry.battery_id == battery_id)
        .order_by(BatteryTelemetry.id.desc()).limit(1)
    )
    task = open_task_for_battery(db, battery_id)
    return BatteryHealth(
        battery_id=b.battery_id,
        vehicle_id=b.vehicle_id,
        state=b.state,
        state_updated_at=b.state_updated_at,
        latest_rul_cycles=b.latest_rul_cycles,
        latest_prediction_at=b.latest_prediction_at,
        latest_cycle_index=latest.cycle_index if latest else None,
        latest_temperature_c=latest.temperature_c if latest else None,
        open_task_id=task.id if task else None,
        allowed_events=[str(e) for e in allowed_events(BatteryState(b.state))],
        thresholds=Thresholds(
            maintenance_rul_cycles=s.maintenance_rul_threshold_cycles,
            critical_rul_cycles=s.critical_rul_threshold_cycles,
            fault_temperature_c=s.fault_temperature_c,
        ),
    )


@router.get("/{battery_id}/history", response_model=BatteryHistory)
def battery_history(battery_id: str, db: DB, limit: int = Query(300, ge=1, le=5000)):
    """Most recent `limit` cycles (telemetry joined with the prediction made from it)."""
    fleet_service.get_battery(db, battery_id)
    rows = db.execute(
        select(BatteryTelemetry, RULPrediction.predicted_rul_cycles)
        .outerjoin(RULPrediction, RULPrediction.telemetry_id == BatteryTelemetry.id)
        .where(BatteryTelemetry.battery_id == battery_id)
        .order_by(BatteryTelemetry.id.desc()).limit(limit)
    ).all()
    points = [
        HistoryPoint(
            recorded_at=t.recorded_at, cycle_index=t.cycle_index, predicted_rul_cycles=rul,
            max_voltage_discharge_v=t.max_voltage_discharge_v, min_voltage_charge_v=t.min_voltage_charge_v,
            discharge_time_s=t.discharge_time_s, temperature_c=t.temperature_c, source=t.source,
        )
        for t, rul in reversed(rows)
    ]
    history = db.scalars(
        select(BatteryStateHistory).where(BatteryStateHistory.battery_id == battery_id)
        .order_by(BatteryStateHistory.id.desc()).limit(100)
    ).all()
    return BatteryHistory(
        battery_id=battery_id, points=points,
        state_history=[StateHistoryOut.model_validate(h) for h in history],
    )


@router.get("/{battery_id}/predictions", response_model=list[PredictionOut])
def battery_predictions(battery_id: str, db: DB, limit: int = Query(100, ge=1, le=1000)):
    fleet_service.get_battery(db, battery_id)
    return db.scalars(
        select(RULPrediction).where(RULPrediction.battery_id == battery_id)
        .order_by(RULPrediction.id.desc()).limit(limit)
    ).all()


@router.get("/{battery_id}/state-history", response_model=list[StateHistoryOut])
def battery_state_history(battery_id: str, db: DB):
    fleet_service.get_battery(db, battery_id)
    return db.scalars(
        select(BatteryStateHistory).where(BatteryStateHistory.battery_id == battery_id)
        .order_by(BatteryStateHistory.id)
    ).all()
