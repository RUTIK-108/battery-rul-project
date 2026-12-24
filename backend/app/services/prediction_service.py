"""On-demand RUL prediction for a registered vehicle (POST /api/v1/predictions/rul)."""
from sqlalchemy.orm import Session

from app.ml.predictor import RULPredictor
from app.models import Vehicle
from app.schemas.battery import PredictionRequest, PredictionResponse
from app.services.commands import CommandPublisher, commit_and_dispatch
from app.services.errors import ConflictError, NotFoundError
from app.services.health_service import apply_prediction


def predict_for_vehicle(
    db: Session, request: PredictionRequest, predictor: RULPredictor, publisher: CommandPublisher | None = None
) -> PredictionResponse:
    vehicle = db.get(Vehicle, request.vehicle_id)
    if vehicle is None:
        raise NotFoundError(f"Vehicle {request.vehicle_id} not found")
    if vehicle.battery is None:
        raise ConflictError(f"Vehicle {request.vehicle_id} has no battery installed")

    # Validation errors (FeatureValidationError) propagate -> HTTP 422.
    result = predictor.predict(request.features.model_dump())
    prediction = apply_prediction(
        db, vehicle.battery, result,
        cycle_index=request.features.cycle_index,
        temperature_c=request.temperature_c,
    )
    commit_and_dispatch(db, publisher)
    return PredictionResponse(
        vehicle_id=vehicle.vehicle_id,
        battery_id=vehicle.battery.battery_id,
        predicted_rul_cycles=round(result.predicted_rul_cycles, 2),
        raw_model_output=result.raw_model_output,
        prediction_timestamp=prediction.created_at,
        battery_status=vehicle.battery.state,
        model_version=result.model_version,
        warnings=list(result.warnings),
    )
