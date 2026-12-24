"""Application settings.

All configuration comes from environment variables (or a local `.env` file),
never from values hard-coded in the source. Every threshold below is a
*policy* you can tune, not a fact derived from the dataset.
"""
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/ml/artifacts — where the frozen model and its model card live.
DEFAULT_MODEL_DIR = Path(__file__).resolve().parent.parent / "ml" / "artifacts"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- General ---
    app_name: str = "EV Battery Fleet Management"
    log_level: str = "INFO"
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:8080"]

    # --- Database ---
    # Local default is a password-free SQLite file; Docker Compose supplies the
    # PostgreSQL URL (built from .env), so no credentials live in source code.
    database_url: str = Field(default="sqlite:///./dev.db")

    # --- ML model ---
    ml_model_dir: Path = DEFAULT_MODEL_DIR
    ml_verify_checksum: bool = True

    # --- MQTT ---
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_client_id: str = "telemetry-processor"
    mqtt_enabled: bool = True  # API publishes maintenance commands to vehicles

    # --- Battery health policy (configurable, NOT derived from the dataset) ---
    maintenance_rul_threshold_cycles: float = 150.0   # at/below -> MAINTENANCE_REQUIRED
    critical_rul_threshold_cycles: float = 50.0       # at/below -> priority P2 (critical)
    fault_temperature_c: float = 60.0                 # applies to (simulated) pack temperature

    # --- Telemetry health ---
    stale_after_seconds: int = 30
    stale_check_interval_seconds: int = 5

    # --- Scheduling ---
    scheduling_policy: str = "severity_then_rul"      # or "fifo"
    auto_assign_tasks: bool = True


@lru_cache
def get_settings() -> Settings:
    """Return one shared Settings object (read once per process)."""
    return Settings()
