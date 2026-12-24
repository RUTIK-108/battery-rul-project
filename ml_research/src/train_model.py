import xgboost as xgb
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_squared_error
import numpy as np
import joblib
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

# Outputs are written inside ml_research/, never into the backend's frozen model copy.
RESEARCH_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = RESEARCH_DIR / "models" / "xgboost_model.pkl"
RESULTS_DIR = RESEARCH_DIR / "results"


def train_model(X, y):

    print("Splitting dataset into training and testing sets...")

    # split dataset
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )

    print("Training XGBoost model...")

    model = xgb.XGBRegressor(
        n_estimators=500,
        learning_rate=0.3,
        max_depth=10,
        objective='reg:squarederror'
    )

    model.fit(X_train, y_train)

    print("Model training completed.")

    # predictions
    predictions = model.predict(X_test)

    # calculate RMSE
    rmse = np.sqrt(mean_squared_error(y_test, predictions))

    print("Model RMSE:", rmse)

    # save trained model
    joblib.dump(model, MODEL_PATH)

    print("Model saved to", MODEL_PATH)

    # -----------------------------
    # SAVE PREDICTIONS CSV
    # -----------------------------

    results_df = pd.DataFrame({
        "Actual_RUL": y_test,
        "Predicted_RUL": predictions
    })
    results_df.to_csv(RESULTS_DIR / "predictions.csv", index=False)
    print("Predictions saved to results/predictions.csv")
    # -----------------------------
    # SAVE METRICS
    # -----------------------------
    with open(RESULTS_DIR / "model_metrics.txt", "w") as f:
        f.write(f"RMSE: {rmse}")
    print("Model metrics saved to results/model_metrics.txt")
    # -----------------------------
    # PLOT ACTUAL vs PREDICTED
    # -----------------------------
    plt.figure(figsize=(8,6))
    plt.scatter(y_test, predictions, alpha=0.5)
    plt.xlabel("Actual RUL")
    plt.ylabel("Predicted RUL")
    plt.title("Actual vs Predicted RUL")
    plt.savefig(RESULTS_DIR / "rul_prediction_plot.png")
    print("Prediction plot saved to results/rul_prediction_plot.png")
    return model