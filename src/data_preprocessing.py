import pandas as pd
def load_data(path):
    data = pd.read_csv(path)
    print("Dataset Shape:", data.shape)
    print(data.head())
    return data
def split_features(data):
    X = data.drop("RUL", axis=1)
    y = data["RUL"]
    return X, y