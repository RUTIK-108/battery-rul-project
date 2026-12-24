"""The feature contract: exactly which inputs the trained model expects.

The contract is read from `artifacts/model_card.json`, generated from the real
training dataset. Each feature has:

* name             - the snake_case name used by the API and MQTT telemetry
* training_column  - the exact column name the XGBoost model was trained on
* unit             - unit of measurement
* training_min/max - the range seen in training (used for warnings, not rejection)
"""
import json
from dataclasses import dataclass
from pathlib import Path

from app.ml.exceptions import ModelLoadError

MODEL_CARD_FILENAME = "model_card.json"


@dataclass(frozen=True)
class FeatureSpec:
    name: str
    training_column: str
    unit: str
    training_min: float
    training_max: float


@dataclass(frozen=True)
class ModelCard:
    model_version: str
    artifact: str
    sha256: str
    rmse: float
    target_unit: str
    features: tuple[FeatureSpec, ...]

    @property
    def feature_names(self) -> list[str]:
        return [f.name for f in self.features]

    @property
    def training_columns(self) -> list[str]:
        """Column names in the exact order the model was trained with."""
        return [f.training_column for f in self.features]


def load_model_card(model_dir: Path) -> ModelCard:
    path = Path(model_dir) / MODEL_CARD_FILENAME
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return ModelCard(
            model_version=raw["model_version"],
            artifact=raw["artifact"],
            sha256=raw["sha256"],
            rmse=float(raw["evaluation"]["rmse"]),
            target_unit=raw["target"]["unit"],
            features=tuple(
                FeatureSpec(
                    name=f["name"],
                    training_column=f["training_column"],
                    unit=f["unit"],
                    training_min=float(f["training_min"]),
                    training_max=float(f["training_max"]),
                )
                for f in raw["features"]
            ),
        )
    except FileNotFoundError as exc:
        raise ModelLoadError(f"Model card not found: {path}") from exc
    except (KeyError, TypeError, ValueError) as exc:
        raise ModelLoadError(f"Model card is malformed: {path} ({exc})") from exc
