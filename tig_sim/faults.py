"""Fault injection. Each fault turns a healthy reading into a faulty one.

A fault returns the value to publish, or None to publish nothing (sensor offline).
New fault? Subclass Fault and add a CLI flag in simulate_mqtt.py.
"""
from __future__ import annotations

from typing import Iterable, Optional


class Fault:
    name = "fault"

    def apply(self, healthy_value: float) -> Optional[float]:
        raise NotImplementedError


class Dead(Fault):
    """Stops publishing -> Grafana shows OFFLINE."""
    name = "dead"

    def apply(self, healthy_value: float) -> Optional[float]:
        return None


class Stuck(Fault):
    """Repeats its first reading forever -> Faulty after 30 min unchanged."""
    name = "stuck"

    def __init__(self) -> None:
        self._frozen: Optional[float] = None

    def apply(self, healthy_value: float) -> Optional[float]:
        if self._frozen is None:
            self._frozen = healthy_value
        return self._frozen


class Spike(Fault):
    """Reports an implausibly high value -> Critical (and Faulty if out of range)."""
    name = "spike"

    def __init__(self, value: float = 150.0) -> None:
        self.value = value

    def apply(self, healthy_value: float) -> Optional[float]:
        return self.value


def build_faults(dead: Iterable[str] = (), stuck: Iterable[str] = (), spike: Iterable[str] = (),
                 spike_value: float = 150.0) -> dict[str, Fault]:
    """Map sensor_id -> fault. A sensor can only have one fault at a time."""
    requested = [(sid, Dead) for sid in dead] + [(sid, Stuck) for sid in stuck] \
        + [(sid, lambda: Spike(spike_value)) for sid in spike]
    faults: dict[str, Fault] = {}
    for sensor_id, factory in requested:
        if sensor_id in faults:
            raise ValueError(f"{sensor_id} has more than one fault")
        faults[sensor_id] = factory()
    return faults
