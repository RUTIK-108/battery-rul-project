import seaborn as sns
import matplotlib.pyplot as plt
def plot_heatmap(data):
    plt.figure(figsize=(10,6))
    sns.heatmap(data.corr(), annot=True)
    plt.title("Battery Feature Correlation")
    plt.show()