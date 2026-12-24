FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /sim
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
# The dataset is mounted read-only by docker-compose at /data.
ENV DATASET_PATH=/data/battery_rul.csv
CMD ["python", "vehicle_simulator.py"]
