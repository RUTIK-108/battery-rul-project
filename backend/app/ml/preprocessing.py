"""Feature transformation layer: raw input -> the exact DataFrame the model expects.

Rules:
* Each feature may be given by its snake_case name (e.g. `cycle_index`) or by
  its original training column name (e.g. `Cycle_Index`), so dicts from the
  original research code keep working.
* Missing, non-numeric, NaN or infinite values are rejected.
* `cycle_index` must be >= 1 (cycle counting in the dataset starts at 1).
* Values outside the training range are ACCEPTED but produce a warning. The
  dataset itself contains extreme values (e.g. negative "Decrement" times), so
  we do not invent tighter physical limits than the data supports.
* Extra fields (e.g. temperature from telemetry) are ignored by the model and
  listed in `ignored_fields`.
"""
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from numbers import Real
from typing import Any

import pandas as pd

from app.ml.exceptions import FeatureValidationError
from app.ml.feature_contract import ModelCard


@dataclass
class FeatureVector:
    frame: pd.DataFrame                     # 1 row, training columns in training order
    warnings: list[str] = field(default_factory=list)
    ignored_fields: list[str] = field(default_factory=list)


def _is_number(value: Any) -> bool:
    # bool is a subclass of int in Python; True/False are not valid measurements.
    return isinstance(value, Real) and not isinstance(value, bool)


def build_feature_vector(raw: Mapping[str, Any], card: ModelCard) -> FeatureVector:
    problems: list[str] = []
    warnings: list[str] = []
    values: dict[str, float] = {}
    used_keys: set[str] = set()

    for spec in card.features:
        has_name = spec.name in raw
        has_column = spec.training_column in raw

        if has_name and has_column and raw[spec.name] != raw[spec.training_column]:
            problems.append(
                f"'{spec.name}' and '{spec.training_column}' were both given with different values"
            )
            continue
        if not has_name and not has_column:
            problems.append(f"missing feature '{spec.name}'")
            continue

        key = spec.name if has_name else spec.training_column
        used_keys.update(k for k in (spec.name, spec.training_column) if k in raw)
        value = raw[key]

        if not _is_number(value):
            problems.append(f"'{spec.name}' must be a number, got {type(value).__name__}")
            continue
        value = float(value)
        if not math.isfinite(value):
            problems.append(f"'{spec.name}' must be finite, got {value}")
            continue
        if spec.name == "cycle_index" and value < 1:
            problems.append(f"'cycle_index' must be >= 1, got {value}")
            continue

        if not spec.training_min <= value <= spec.training_max:
            warnings.append(
                f"'{spec.name}'={value} is outside the training range "
                f"[{spec.training_min}, {spec.training_max}] {spec.unit}; prediction is an extrapolation"
            )
        values[spec.training_column] = value

    if problems:
        raise FeatureValidationError(problems)

    frame = pd.DataFrame([values], columns=card.training_columns)
    ignored = sorted(k for k in raw if k not in used_keys)
    return FeatureVector(frame=frame, warnings=warnings, ignored_fields=ignored)
