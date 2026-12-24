"""Unit tests for the RUL prediction service."""
import json
import shutil

import numpy as np
import pytest

from app.core.config import DEFAULT_MODEL_DIR
from app.ml.exceptions import FeatureValidationError, ModelLoadError, PredictionError
from app.ml.predictor import RULPredictor, get_predictor


def test_prediction_matches_original_research_code(predictor, dataset):
    """Same result as ml_research/src/predict_rul.py: model.predict(DataFrame([row]))."""
    row = dataset.drop("RUL", axis=1).iloc[500].to_dict()
    result = predictor.predict(row)
    expected = predictor.predict_frame(dataset.drop("RUL", axis=1).iloc[[500]])[0]
    assert result.raw_model_output == pytest.approx(expected)
    assert result.predicted_rul_cycles == pytest.approx(expected)
    assert result.model_version == "xgboost_rul_v1"


def test_prediction_is_close_to_true_rul_for_known_row(predictor, dataset):
    row = dataset.iloc[500]
    result = predictor.predict(row.drop("RUL").to_dict())
    # Within ~3x the historical RMSE; a sanity check, not an accuracy claim.
    assert abs(result.predicted_rul_cycles - row["RUL"]) < 15


def test_predict_many_equals_individual_predictions(predictor, dataset):
    rows = [r.to_dict() for _, r in dataset.drop("RUL", axis=1).iloc[:5].iterrows()]
    batch = predictor.predict_many(rows)
    single = [predictor.predict(r) for r in rows]
    assert [b.raw_model_output for b in batch] == pytest.approx([s.raw_model_output for s in single])


def test_predict_many_empty_list(predictor):
    assert predictor.predict_many([]) == []


def test_invalid_features_raise_validation_error(predictor, valid_features):
    del valid_features["discharge_time_s"]
    with pytest.raises(FeatureValidationError):
        predictor.predict(valid_features)


def test_negative_model_output_is_clipped_to_zero(predictor, valid_features, monkeypatch):
    monkeypatch.setattr(predictor._model, "predict", lambda frame: np.array([-2.5]))
    result = predictor.predict(valid_features)
    assert result.raw_model_output == -2.5
    assert result.predicted_rul_cycles == 0.0
    assert any("clipped" in w for w in result.warnings)


def test_model_failure_becomes_prediction_error(predictor, valid_features, monkeypatch):
    def broken(frame):
        raise RuntimeError("boom")

    monkeypatch.setattr(predictor._model, "predict", broken)
    with pytest.raises(PredictionError):
        predictor.predict(valid_features)


def test_checksum_mismatch_refuses_to_load(tmp_path):
    model_dir = tmp_path / "artifacts"
    shutil.copytree(DEFAULT_MODEL_DIR, model_dir)
    card_path = model_dir / "model_card.json"
    card = json.loads(card_path.read_text())
    card["sha256"] = "0" * 64
    card_path.write_text(json.dumps(card))
    with pytest.raises(ModelLoadError, match="Checksum mismatch"):
        RULPredictor(model_dir)


def test_missing_model_card_raises(tmp_path):
    with pytest.raises(ModelLoadError, match="Model card not found"):
        RULPredictor(tmp_path)


def test_get_predictor_loads_model_only_once():
    assert get_predictor() is get_predictor()
