"""Proves the backend uses the original model without changing its behaviour.

Re-creates the exact test split from ml_research/src/train_model.py
(test_size=0.2, random_state=42) and checks the backend reproduces the
historical predictions and RMSE = 3.4954.
"""
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from tests.conftest import HISTORICAL_PREDICTIONS_PATH


def test_backend_reproduces_historical_predictions_and_rmse(predictor, dataset):
    X = dataset.drop("RUL", axis=1)
    y = dataset["RUL"]
    _, X_test, _, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    predictions = predictor.predict_frame(X_test)
    historical = pd.read_csv(HISTORICAL_PREDICTIONS_PATH)

    # Same test rows as the original run...
    assert np.array_equal(historical["Actual_RUL"].to_numpy(), y_test.to_numpy())
    # ...and the same predictions (CSV stores float32 text, so allow tiny rounding).
    assert np.allclose(predictions, historical["Predicted_RUL"].to_numpy(), atol=1e-3)

    rmse = float(np.sqrt(np.mean((y_test.to_numpy() - predictions) ** 2)))
    assert abs(rmse - predictor.card.rmse) < 1e-3
