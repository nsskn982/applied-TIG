"""Encoders for sample data. Kept separate so a new format doesn't touch the models."""
from __future__ import annotations

from datetime import datetime

MEASUREMENT = "env"
CSV_HEADER = "time,sensor_id,value"


def to_line_protocol(sensor_id: str, value: float, ts: datetime) -> str:
    """InfluxDB line protocol, second precision (matches `influx write --precision s`)."""
    return f"{MEASUREMENT},sensor_id={sensor_id} value={value} {int(ts.timestamp())}"


def to_csv_row(sensor_id: str, value: float, ts: datetime) -> str:
    return f"{ts.strftime('%Y-%m-%dT%H:%M:%SZ')},{sensor_id},{value}"
