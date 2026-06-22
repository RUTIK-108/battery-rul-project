import pandas as pd

def predict_rul(model, battery_data):

    # convert dictionary to dataframe
    df = pd.DataFrame([battery_data])

    # predict RUL
    prediction = model.predict(df)

    return float(prediction[0])