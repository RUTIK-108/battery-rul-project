print("Program started...")

# import functions from src folder
from pathlib import Path

# Dataset lives at the repository root so the backend, simulator and tests share one copy.
DATASET_PATH = Path(__file__).resolve().parent.parent / "dataset" / "battery_rul.csv"
from src.data_preprocessing import load_data, split_features
from src.train_model import train_model
from src.predict_rul import predict_rul
from src.fair_pricing import calculate_price


def main():

    # Step 1: Load dataset
    data = load_data(DATASET_PATH)

    # Step 2: Separate features and target
    X, y = split_features(data)

    print("Feature columns:")
    print(X.columns)

    print("Target column: RUL")

    # Step 3: Train XGBoost model
    model = train_model(X, y)

    print("Model training completed successfully!")

    # --------------------------------
    # Example battery data (vehicle)
    # --------------------------------

    vehicle = {
        "Cycle_Index": 100,
        "Discharge Time (s)": 2500,
        "Decrement 3.6-3.4V (s)": 1100,
        "Max. Voltage Dischar. (V)": 4.2,
        "Min. Voltage Charg. (V)": 3.5,
        "Time at 4.15V (s)": 2000,
        "Time constant current (s)": 6700,
        "Charging time (s)": 10000
    }

    # --------------------------------
    # Example battery data (station)
    # --------------------------------

    station = {
        "Cycle_Index": 90,
        "Discharge Time (s)": 2600,
        "Decrement 3.6-3.4V (s)": 1150,
        "Max. Voltage Dischar. (V)": 4.19,
        "Min. Voltage Charg. (V)": 3.52,
        "Time at 4.15V (s)": 2100,
        "Time constant current (s)": 6800,
        "Charging time (s)": 10500
    }

    # --------------------------------
    # Predict RUL using trained model
    # --------------------------------

    vehicle["RUL"] = predict_rul(model, vehicle)
    station["RUL"] = predict_rul(model, station)

    # --------------------------------
    # Calculate fair price
    # --------------------------------

    price = calculate_price(vehicle, station)

    # --------------------------------
    # Print results
    # --------------------------------

    print("\n--- Battery Swap Pricing Result ---")

    print("Vehicle Battery RUL:", vehicle["RUL"])
    print("Station Battery RUL:", station["RUL"])

    print("Battery Swap Price:", price)


# run main function
if __name__ == "__main__":
    main()

print("Program finished.")