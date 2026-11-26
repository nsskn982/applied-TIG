"""Healthy-sensor behaviour, one model per sensor type.

New sensor type? Write a function and decorate it with @register("<type>").
Every model stays inside the sensor's normal_min..normal_max band, so healthy
sensors never trigger Warning on their own; only injected faults do.
"""
from __future__ import annotations

import math
import random
from datetime import datetime
from typing import Callable

from .catalogue import Sensor

ValueModel = Callable[[Sensor, datetime, random.Random], float]

_MODELS: dict[str, ValueModel] = {}

PEAK_HOUR = 15.0            # daily maximum at 15:00
OFFICE_HOURS = (8, 18)      # CO2 rises while people are in the lab
OFFICE_CO2_BOOST = 150.0    # ppm


def register(*sensor_types: str) -> Callable[[ValueModel], ValueModel]:
    def decorator(fn: ValueModel) -> ValueModel:
        for t in sensor_types:
            _MODELS[t] = fn
        return fn
    return decorator


def _hour(ts: datetime) -> float:
    return ts.hour + ts.minute / 60 + ts.second / 3600


def _daily_wave(ts: datetime) -> float:
    """-1..1, peaking at PEAK_HOUR."""
    return math.cos(2 * math.pi * (_hour(ts) - PEAK_HOUR) / 24)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


@register("temperature", "humidity")
def daily_sine(sensor: Sensor, ts: datetime, rng: random.Random) -> float:
    mid = (sensor.normal_min + sensor.normal_max) / 2
    amp = (sensor.normal_max - sensor.normal_min) / 2
    value = mid + 0.9 * amp * _daily_wave(ts) + rng.gauss(0, 0.05 * amp)
    return round(_clamp(value, sensor.normal_min, sensor.normal_max), 2)


@register("co2")
def office_hours(sensor: Sensor, ts: datetime, rng: random.Random) -> float:
    low, high = sensor.normal_min, sensor.normal_max - OFFICE_CO2_BOOST
    mid, amp = (low + high) / 2, (high - low) / 2
    value = mid + 0.9 * amp * _daily_wave(ts) + rng.gauss(0, 0.03 * amp)
    if OFFICE_HOURS[0] <= ts.hour < OFFICE_HOURS[1]:
        value += OFFICE_CO2_BOOST
    return round(_clamp(value, sensor.normal_min, sensor.normal_max), 1)


def value_for(sensor: Sensor, ts: datetime, rng: random.Random) -> float:
    try:
        model = _MODELS[sensor.type]
    except KeyError:
        raise ValueError(f"No value model registered for sensor type {sensor.type!r}") from None
    return model(sensor, ts, rng)


def registered_types() -> list[str]:
    return sorted(_MODELS)
