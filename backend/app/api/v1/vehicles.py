from fastapi import APIRouter, Query, Response, status
from sqlalchemy import select

from app.api.deps import DB, Paging
from app.models import BatteryTelemetry
from app.schemas.common import Page
from app.schemas.fleet import OperationalStatus, VehicleCreate, VehicleDetail, VehicleOut, VehicleUpdate
from app.schemas.telemetry import TelemetryOut
from app.services import fleet_service
from app.services.maintenance_service import open_task_for_battery

router = APIRouter(prefix="/vehicles", tags=["Vehicles"])


def _detail(db, vehicle) -> VehicleDetail:
    detail = VehicleDetail.model_validate(vehicle)
    latest = fleet_service.latest_telemetry(db, vehicle.vehicle_id)
    detail.latest_telemetry = TelemetryOut.model_validate(latest) if latest else None
    if vehicle.battery:
        task = open_task_for_battery(db, vehicle.battery.battery_id)
        detail.open_task_id = task.id if task else None
    return detail


@router.get("", response_model=Page[VehicleOut])
def list_vehicles(db: DB, page: Paging, operational_status: OperationalStatus | None = None):
    items, total = fleet_service.list_vehicles(db, page.limit, page.offset, operational_status)
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)


@router.post("", response_model=VehicleDetail, status_code=status.HTTP_201_CREATED)
def register_vehicle(data: VehicleCreate, db: DB):
    vehicle = fleet_service.register_vehicle(db, data)
    db.commit()
    return _detail(db, vehicle)


@router.get("/{vehicle_id}", response_model=VehicleDetail)
def get_vehicle(vehicle_id: str, db: DB):
    return _detail(db, fleet_service.get_vehicle(db, vehicle_id))


@router.put("/{vehicle_id}", response_model=VehicleDetail)
def update_vehicle(vehicle_id: str, data: VehicleUpdate, db: DB):
    vehicle = fleet_service.update_vehicle(db, vehicle_id, data)
    db.commit()
    return _detail(db, vehicle)


@router.delete("/{vehicle_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_vehicle(vehicle_id: str, db: DB):
    fleet_service.delete_vehicle(db, vehicle_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{vehicle_id}/telemetry", response_model=list[TelemetryOut])
def vehicle_telemetry(vehicle_id: str, db: DB, limit: int = Query(100, ge=1, le=1000)):
    fleet_service.get_vehicle(db, vehicle_id)
    rows = db.scalars(
        select(BatteryTelemetry).where(BatteryTelemetry.vehicle_id == vehicle_id)
        .order_by(BatteryTelemetry.id.desc()).limit(limit)
    ).all()
    return list(reversed(rows))
