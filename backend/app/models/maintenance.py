"""Maintenance stations, tasks, task history, and system events."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.database.session import Base
from app.scheduling.task_states import TaskStatus


class MaintenanceStation(Base):
    __tablename__ = "maintenance_stations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    location: Mapped[str | None] = mapped_column(String(200))
    capacity: Mapped[int] = mapped_column(Integer, default=1)        # concurrent tasks
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MaintenanceTask(Base):
    __tablename__ = "maintenance_tasks"
    __table_args__ = (Index("ix_tasks_status_station", "status", "station_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    battery_id: Mapped[str] = mapped_column(ForeignKey("batteries.battery_id", ondelete="CASCADE"), index=True)
    vehicle_id: Mapped[str | None] = mapped_column(ForeignKey("vehicles.vehicle_id", ondelete="CASCADE"))
    station_id: Mapped[int | None] = mapped_column(ForeignKey("maintenance_stations.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(16), default=TaskStatus.PENDING)
    severity: Mapped[str] = mapped_column(String(16))
    priority: Mapped[str] = mapped_column(String(4))                   # P1..P4
    reason: Mapped[str] = mapped_column(String(255))
    predicted_rul_cycles: Mapped[float | None] = mapped_column(Float)  # latest known, drives ordering
    failure_reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    station: Mapped[MaintenanceStation | None] = relationship()


class MaintenanceTaskEvent(Base):
    """Task history: one row per status change (or reassignment)."""
    __tablename__ = "maintenance_task_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("maintenance_tasks.id", ondelete="CASCADE"), index=True)
    from_status: Mapped[str | None] = mapped_column(String(16))
    to_status: Mapped[str] = mapped_column(String(16))
    station_id: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SystemEvent(Base):
    """Alerts and audit log: faults, stale telemetry, invalid messages, etc."""
    __tablename__ = "system_events"
    __table_args__ = (Index("ix_events_time", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_type: Mapped[str] = mapped_column(String(48), index=True)
    severity: Mapped[str] = mapped_column(String(16), index=True)     # INFO | WARNING | CRITICAL
    vehicle_id: Mapped[str | None] = mapped_column(ForeignKey("vehicles.vehicle_id", ondelete="CASCADE"))
    battery_id: Mapped[str | None] = mapped_column(ForeignKey("batteries.battery_id", ondelete="CASCADE"))
    message: Mapped[str] = mapped_column(String(500))
    details: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
