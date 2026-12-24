"""FastAPI application: routes, error handling, CORS, health check.

Run locally:  uvicorn app.main:app --reload      (from the backend/ folder)
API docs:     http://localhost:8000/docs
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.v1 import batteries, dashboard, maintenance, predictions, vehicles
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database.session import SessionLocal
from app.ml.exceptions import FeatureValidationError, ModelLoadError, PredictionError
from app.ml.predictor import get_predictor
from app.scheduling.task_states import InvalidTaskTransitionError
from app.services.errors import ConflictError, NotFoundError
from app.state_machine.machine import InvalidTransitionError

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Load the model at startup so the first request is fast and a bad model
    # file is reported immediately (the health check then shows it).
    try:
        get_predictor()
    except ModelLoadError as exc:
        logger.error("Model failed to load: %s", exc)
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description=(
        "Fleet monitoring, RUL prediction (XGBoost, RUL in charge cycles), battery lifecycle "
        "state machine and maintenance scheduling. Telemetry in this deployment is SIMULATED "
        "by replaying the training dataset."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"
for module in (vehicles, batteries, predictions, maintenance, dashboard):
    app.include_router(module.router, prefix=API_PREFIX)


# ---------- error handling: service exceptions -> HTTP status codes ----------

def _error(code: int, detail) -> JSONResponse:
    return JSONResponse(status_code=code, content={"detail": detail})


@app.exception_handler(NotFoundError)
async def not_found(_: Request, exc: NotFoundError):
    return _error(status.HTTP_404_NOT_FOUND, str(exc))


@app.exception_handler(ConflictError)
@app.exception_handler(InvalidTransitionError)
@app.exception_handler(InvalidTaskTransitionError)
async def conflict(_: Request, exc: Exception):
    return _error(status.HTTP_409_CONFLICT, str(exc))


@app.exception_handler(FeatureValidationError)
async def invalid_features(_: Request, exc: FeatureValidationError):
    return _error(status.HTTP_422_UNPROCESSABLE_ENTITY, exc.problems)


@app.exception_handler(ModelLoadError)
async def model_unavailable(_: Request, exc: ModelLoadError):
    return _error(status.HTTP_503_SERVICE_UNAVAILABLE, f"Prediction model unavailable: {exc}")


@app.exception_handler(PredictionError)
async def prediction_failed(_: Request, exc: PredictionError):
    logger.exception("Prediction failed")
    return _error(status.HTTP_500_INTERNAL_SERVER_ERROR, "Prediction failed")


# ---------- health ----------

@app.get("/health", tags=["Health"])
def health():
    """Used by Docker health checks: database reachable and model loaded."""
    checks = {"database": "ok", "model": "ok"}
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception as exc:
        checks["database"] = f"error: {exc.__class__.__name__}"
    try:
        checks["model_version"] = get_predictor().model_version
    except ModelLoadError as exc:
        checks["model"] = f"error: {exc}"
    healthy = checks["database"] == "ok" and checks["model"] == "ok"
    return JSONResponse(status_code=200 if healthy else 503, content={"status": "ok" if healthy else "degraded", **checks})
