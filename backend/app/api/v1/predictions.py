from fastapi import APIRouter

from app.api.deps import DB, Predictor, Publisher
from app.schemas.battery import PredictionRequest, PredictionResponse
from app.services.prediction_service import predict_for_vehicle

router = APIRouter(prefix="/predictions", tags=["RUL Prediction"])


@router.post("/rul", response_model=PredictionResponse)
def predict_rul(request: PredictionRequest, db: DB, predictor: Predictor, publisher: Publisher):
    """Predict Remaining Useful Life (in cycles) for a vehicle's installed battery.

    The prediction is stored and evaluated by the battery state machine exactly like
    telemetry arriving over MQTT.
    """
    return predict_for_vehicle(db, request, predictor, publisher)
