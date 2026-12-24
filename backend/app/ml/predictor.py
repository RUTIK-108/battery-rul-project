"""RUL prediction service.

`RULPredictor` loads the frozen XGBoost model ONCE and reuses it for every
request. Loading an 8.6 MB model per request would add latency and waste memory.

On load it checks that:
1. the model file's SHA-256 matches the model card (we're using the exact model
   that produced RMSE 3.49), and
2. the model's own feature names match the contract, in the same order.
"""
import hashlib
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from app.core.config import get_settings
from app.ml.exceptions import ModelLoadError, PredictionError
from app.ml.feature_contract import ModelCard, load_model_card
from app.ml.preprocessing import build_feature_vector

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PredictionResult:
    predicted_rul_cycles: float      # clipped at 0: a battery cannot have negative life left
    raw_model_output: float          # exactly what XGBoost returned
    model_version: str
    warnings: tuple[str, ...] = ()
    ignored_fields: tuple[str, ...] = ()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class RULPredictor:
    def __init__(self, model_dir: Path, verify_checksum: bool = True) -> None:
        self.card: ModelCard = load_model_card(model_dir)
        model_path = Path(model_dir) / self.card.artifact
        if not model_path.is_file():
            raise ModelLoadError(f"Model file not found: {model_path}")

        if verify_checksum:
            actual = _sha256(model_path)
            if actual != self.card.sha256:
                raise ModelLoadError(
                    f"Checksum mismatch for {model_path.name}: expected {self.card.sha256}, got {actual}"
                )

        try:
            self._model = joblib.load(model_path)
        except Exception as exc:  # joblib can raise many error types for a bad file
            raise ModelLoadError(f"Could not load model {model_path}: {exc}") from exc

        model_columns = [str(c) for c in getattr(self._model, "feature_names_in_", [])]
        if model_columns != self.card.training_columns:
            raise ModelLoadError(
                f"Model features {model_columns} do not match the contract {self.card.training_columns}"
            )
        logger.info("Loaded RUL model %s from %s", self.card.model_version, model_path)

    @property
    def model_version(self) -> str:
        return self.card.model_version

    def predict_frame(self, frame: pd.DataFrame) -> np.ndarray:
        """Raw model output for an already-prepared DataFrame (training column names)."""
        try:
            return np.asarray(self._model.predict(frame[self.card.training_columns]), dtype=float)
        except Exception as exc:
            raise PredictionError(f"Model prediction failed: {exc}") from exc

    def predict(self, features: Mapping[str, Any]) -> PredictionResult:
        """Validate one set of features and predict its RUL (in cycles)."""
        return self.predict_many([features])[0]

    def predict_many(self, records: Sequence[Mapping[str, Any]]) -> list[PredictionResult]:
        """Validate and predict several records with one model call (faster than a loop)."""
        if not records:
            return []
        vectors = [build_feature_vector(r, self.card) for r in records]
        raw = self.predict_frame(pd.concat([v.frame for v in vectors], ignore_index=True))

        results: list[PredictionResult] = []
        for vector, value in zip(vectors, raw):
            warnings = list(vector.warnings)
            if value < 0:
                warnings.append(f"model returned {value:.4f}; clipped to 0 cycles")
            results.append(
                PredictionResult(
                    predicted_rul_cycles=max(0.0, float(value)),
                    raw_model_output=float(value),
                    model_version=self.card.model_version,
                    warnings=tuple(warnings),
                    ignored_fields=tuple(vector.ignored_fields),
                )
            )
        return results


@lru_cache
def get_predictor() -> RULPredictor:
    """The single shared predictor for this process (created on first use)."""
    settings = get_settings()
    return RULPredictor(settings.ml_model_dir, verify_checksum=settings.ml_verify_checksum)
