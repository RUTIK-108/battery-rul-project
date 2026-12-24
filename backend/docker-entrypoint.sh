#!/bin/sh
# One image, two roles:
#   api        -> apply migrations, seed demo data, start the FastAPI server
#   processor  -> run the MQTT telemetry processor
set -e
case "$1" in
  api)
    alembic upgrade head
    python -m app.seed
    exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log
    ;;
  processor)
    exec python -m app.mqtt.processor
    ;;
  *)
    exec "$@"
    ;;
esac
