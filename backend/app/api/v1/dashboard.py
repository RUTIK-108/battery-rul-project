from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.deps import DB, Paging, Predictor, Publisher
from app.models import SystemEvent
from app.schemas.common import Page
from app.schemas.dashboard import ActiveCondition, EventOut, FleetStatusRow, Overview
from app.schemas.telemetry import IngestResult, TelemetryMessage
from app.services import dashboard_service
from app.services.telemetry_service import ingest_telemetry

router = APIRouter(tags=["Dashboard"])


@router.get("/dashboard/overview", response_model=Overview)
def overview(db: DB):
    return dashboard_service.overview(db)


@router.get("/dashboard/fleet-status", response_model=list[FleetStatusRow])
def fleet_status(db: DB):
    return dashboard_service.fleet_status(db)


@router.get("/alerts/active", response_model=list[ActiveCondition], tags=["Alerts"])
def active_alerts(db: DB):
    """Conditions that are true right now (stale vehicles, faults, maintenance due)."""
    return dashboard_service.active_conditions(db)


@router.get("/events", response_model=Page[EventOut], tags=["Alerts"])
def list_events(
    db: DB, page: Paging,
    severity: str | None = Query(None, pattern="^(INFO|WARNING|CRITICAL)$"),
    event_type: str | None = None,
    vehicle_id: str | None = None,
):
    query = select(SystemEvent)
    if severity:
        query = query.where(SystemEvent.severity == severity)
    if event_type:
        query = query.where(SystemEvent.event_type == event_type)
    if vehicle_id:
        query = query.where(SystemEvent.vehicle_id == vehicle_id)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(query.order_by(SystemEvent.id.desc()).limit(page.limit).offset(page.offset)).all()
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)


@router.post("/telemetry", response_model=IngestResult, tags=["Telemetry"])
def ingest(message: TelemetryMessage, db: DB, predictor: Predictor, publisher: Publisher):
    """HTTP alternative to MQTT for sending one telemetry message (same pipeline)."""
    return ingest_telemetry(db, message, predictor, publisher)
