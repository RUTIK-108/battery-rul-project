# Battery RUL Prediction & Fair Pricing for EV Battery Swapping

A Machine Learning-based system that predicts the Remaining Useful Life (RUL) of electric vehicle batteries and calculates a fair battery swapping price using battery health information.

## Project Overview

Battery swapping is becoming an important solution for reducing EV charging time. However, batteries exchanged during swapping may have different health conditions, leading to unfair pricing.

This project uses XGBoost Regression to predict battery Remaining Useful Life (RUL) and applies a pricing model to determine a fair battery swap cost based on battery health.

---

## Features

- Battery RUL prediction using Machine Learning
- XGBoost Regressor implementation
- Automatic model training and evaluation
- Fair battery swap pricing mechanism
- Prediction visualization
- Performance metrics generation
- CSV export of predicted results

---

## Tech Stack

### Programming Language
- Python

### Libraries
- XGBoost
- Pandas
- NumPy
- Scikit-learn
- Matplotlib
- Joblib

---

## Project Structure

```text
battery_rul_project/
│
├── dataset/
│   └── battery_rul.csv
│
├── models/
│   └── xgboost_model.pkl
│
├── results/
│   ├── model_metrics.txt
│   ├── predictions.csv
│   └── rul_prediction_plot.png
│
├── src/
│   ├── data_preprocessing.py
│   ├── train_model.py
│   ├── predict_rul.py
│   ├── fair_pricing.py
│   └── visualization.py
│
└── main.py
```

---

## Dataset Features

The model uses the following battery parameters:

- Cycle_Index
- Discharge Time (s)
- Decrement 3.6-3.4V (s)
- Max. Voltage Dischar. (V)
- Min. Voltage Charg. (V)
- Time at 4.15V (s)
- Time Constant Current (s)
- Charging Time (s)

### Target Variable

- RUL (Remaining Useful Life)

---

## Working

### Step 1: Load Dataset
Battery health data is loaded and preprocessed.

### Step 2: Train Model
An XGBoost Regressor is trained on historical battery degradation data.

### Step 3: Predict Battery RUL
The trained model predicts the remaining useful life of:

- Vehicle Battery
- Station Battery

### Step 4: Fair Pricing Calculation
The battery swap price is calculated using the difference between predicted RUL values.

---

## Model Details

### Algorithm

- XGBoost Regressor

### Evaluation Metric

- Root Mean Squared Error (RMSE)

---

## Installation

Clone the repository:

```bash
git clone https://github.com/YOUR_USERNAME/battery-rul-project.git
cd battery-rul-project
```

Install dependencies:

```bash
pip install pandas numpy scikit-learn matplotlib xgboost joblib
```

Run the project:

```bash
python main.py
```

---

## Output

The project generates:

- Trained XGBoost model
- Predicted RUL values
- Fair battery swapping price
- Prediction CSV file
- Actual vs Predicted RUL plot
- RMSE evaluation metrics

---

## Applications

- EV Battery Swapping Stations
- Battery Health Monitoring
- Predictive Maintenance
- Fleet Battery Management
- Smart Energy Systems

---

## Authors

Kudache Rutik Anil  
B.Tech Electrical Engineering  
National Institute of Technology Calicut

Nikhil Verma  
B.Tech Electrical Engineering  
National Institute of Technology Calicut

---

## License

This project is developed for educational and research purposes.