"""The Alembic migration builds exactly the schema the models describe."""
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect

from app.database.session import Base

BACKEND = Path(__file__).resolve().parents[1]


def test_migration_matches_models(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'migrate.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    from app.core.config import get_settings
    get_settings.cache_clear()
    try:
        cfg = Config(str(BACKEND / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND / "alembic"))
        command.upgrade(cfg, "head")
    finally:
        get_settings.cache_clear()

    engine = create_engine(url)
    tables = set(inspect(engine).get_table_names())
    assert {"vehicles", "batteries", "battery_telemetry", "rul_predictions", "battery_state_history",
            "maintenance_tasks", "maintenance_stations", "system_events"} <= tables
    with engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
