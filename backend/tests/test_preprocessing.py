"""Unit tests for the feature transformation layer."""
import math

import pytest

from app.ml.exceptions import FeatureValidationError
from app.ml.preprocessing import build_feature_vector


def test_valid_input_produces_frame_in_training_column_order(valid_features, card):
    vector = build_feature_vector(valid_features, card)
    assert list(vector.frame.columns) == card.training_columns
    assert vector.frame.shape == (1, 8)
    assert vector.frame.iloc[0]["Cycle_Index"] == 1.0
    assert vector.warnings == []


def test_original_training_column_names_are_accepted(dataset, card):
    row = dataset.drop("RUL", axis=1).iloc[0].to_dict()   # e.g. {"Cycle_Index": 1.0, ...}
    vector = build_feature_vector(row, card)
    assert vector.frame.iloc[0].to_dict() == row


def test_key_order_does_not_matter(valid_features, card):
    reversed_input = dict(reversed(list(valid_features.items())))
    a = build_feature_vector(valid_features, card).frame
    b = build_feature_vector(reversed_input, card).frame
    assert a.equals(b)


def test_missing_features_are_all_reported(valid_features, card):
    del valid_features["cycle_index"]
    del valid_features["charging_time_s"]
    with pytest.raises(FeatureValidationError) as exc:
        build_feature_vector(valid_features, card)
    assert len(exc.value.problems) == 2


@pytest.mark.parametrize("bad_value", ["3.7", None, True, math.nan, math.inf])
def test_non_numeric_or_non_finite_values_are_rejected(valid_features, card, bad_value):
    valid_features["max_voltage_discharge_v"] = bad_value
    with pytest.raises(FeatureValidationError):
        build_feature_vector(valid_features, card)


def test_cycle_index_below_one_is_rejected(valid_features, card):
    valid_features["cycle_index"] = 0
    with pytest.raises(FeatureValidationError, match="cycle_index"):
        build_feature_vector(valid_features, card)


def test_out_of_training_range_is_accepted_with_warning(valid_features, card):
    valid_features["max_voltage_discharge_v"] = 5.0   # training max is 4.363 V
    vector = build_feature_vector(valid_features, card)
    assert len(vector.warnings) == 1
    assert "max_voltage_discharge_v" in vector.warnings[0]


def test_extra_telemetry_fields_are_ignored_not_passed_to_model(valid_features, card):
    valid_features["temperature_c"] = 31.5
    vector = build_feature_vector(valid_features, card)
    assert "temperature_c" not in vector.frame.columns
    assert vector.ignored_fields == ["temperature_c"]


def test_conflicting_duplicate_names_are_rejected(valid_features, card):
    valid_features["Cycle_Index"] = 99.0   # conflicts with cycle_index = 1.0
    with pytest.raises(FeatureValidationError, match="different values"):
        build_feature_vector(valid_features, card)
