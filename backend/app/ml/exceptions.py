"""Errors raised by the ML layer.

The API layer (Phase 3/4) turns these into HTTP responses:
FeatureValidationError -> 422, ModelLoadError/PredictionError -> 500/503.
"""


class MLError(Exception):
    """Base class for every error raised by app.ml."""


class ModelLoadError(MLError):
    """The model file or model card is missing, corrupted or does not match."""


class FeatureValidationError(MLError):
    """Input features are missing or invalid. `problems` lists every issue found."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("; ".join(problems))


class PredictionError(MLError):
    """The model failed while computing a prediction."""
