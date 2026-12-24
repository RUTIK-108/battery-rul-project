"""Logging setup shared by the API and the telemetry processor."""
import logging
import sys


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=level.upper(),
        format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
        stream=sys.stdout,
        force=True,
    )
    # Uvicorn's access log is noisy with dashboard polling; keep warnings only.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
