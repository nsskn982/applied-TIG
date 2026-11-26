"""Load the sensor catalogue shared with PostgreSQL (config/sensors.csv)."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CATALOGUE = Path(__file__).resolve().parent.parent / "config" / "sensors.csv"


@dataclass(frozen=True)
class Sensor:
    sensor_id: str
    location: str
    type: str
    unit: str
    model: str
    normal_min: float
    normal_max: float
    warn_max: float
    crit_max: float
    range_min: float
    range_max: float
    active: bool


_FLOAT_FIELDS = ("normal_min", "normal_max", "warn_max", "crit_max", "range_min", "range_max")


def _parse(row: dict[str, str]) -> Sensor:
    values: dict = dict(row)
    for name in _FLOAT_FIELDS:
        values[name] = float(row[name])
    values["active"] = row["active"].strip().lower() in ("true", "t", "1", "yes")
    return Sensor(**values)


def load_sensors(path: Path | str = DEFAULT_CATALOGUE, only_active: bool = True) -> list[Sensor]:
    with open(path, newline="", encoding="utf-8") as f:
        sensors = [_parse(row) for row in csv.DictReader(f)]
    return [s for s in sensors if s.active or not only_active]
