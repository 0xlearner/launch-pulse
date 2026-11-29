"""Structured JSON logging. Each record carries the layer and the pipeline_run_id, so logs from
ingestion, dbt and export can be joined on one id."""

from __future__ import annotations

import datetime as dt
import json
import logging
import sys

_RESERVED = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    def __init__(self, layer: str, pipeline_run_id: str):
        super().__init__()
        self.layer = layer
        self.pipeline_run_id = pipeline_run_id

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": dt.datetime.fromtimestamp(record.created, dt.UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "layer": self.layer,
            "pipeline_run_id": self.pipeline_run_id,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        payload.update({k: v for k, v in record.__dict__.items() if k not in _RESERVED})
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


class BufferHandler(logging.Handler):
    """Keeps formatted lines in memory so the run's log can be uploaded to storage at the end."""

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))


def setup_logging(layer: str, pipeline_run_id: str, level: int = logging.INFO) -> BufferHandler:
    formatter = JsonFormatter(layer, pipeline_run_id)
    stream = logging.StreamHandler(sys.stdout)
    buffer = BufferHandler()
    for h in (stream, buffer):
        h.setFormatter(formatter)
    root = logging.getLogger("launch_pulse")
    root.handlers[:] = [stream, buffer]
    root.setLevel(level)
    root.propagate = False
    # apify-client logs its own run progress; keep it, but quieter.
    logging.getLogger("apify_client").setLevel(logging.WARNING)
    return buffer
