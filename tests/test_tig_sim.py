"""Run with: python -m unittest discover tests"""
import dataclasses
import random
import unittest
from datetime import datetime, timedelta, timezone

from tig_sim.catalogue import load_sensors
from tig_sim.faults import Dead, Spike, Stuck, build_faults
from tig_sim.formats import to_line_protocol
from tig_sim.models import registered_types, value_for

DAY = datetime(2026, 11, 24, tzinfo=timezone.utc)


def day_of_values(sensor, rng):
    return [value_for(sensor, DAY + timedelta(minutes=5 * i), rng) for i in range(288)]


class CatalogueTest(unittest.TestCase):
    def test_loads_five_sensors_with_models(self):
        sensors = load_sensors()
        self.assertEqual([s.sensor_id for s in sensors], ["S001", "S002", "S003", "S004", "S005"])
        for s in sensors:
            self.assertIn(s.type, registered_types())
            self.assertLess(s.normal_max, s.warn_max)
            self.assertLess(s.warn_max, s.crit_max)


class ModelTest(unittest.TestCase):
    def test_healthy_values_stay_in_normal_band(self):
        rng = random.Random(1)
        for s in load_sensors():
            values = day_of_values(s, rng)
            self.assertGreaterEqual(min(values), s.normal_min, s.sensor_id)
            self.assertLessEqual(max(values), s.normal_max, s.sensor_id)
            self.assertGreater(max(values) - min(values), 0, f"{s.sensor_id} would look stuck")

    def test_temperature_peaks_in_afternoon(self):
        s = next(s for s in load_sensors() if s.type == "temperature")
        rng = random.Random(1)
        self.assertGreater(value_for(s, DAY.replace(hour=15), rng), value_for(s, DAY.replace(hour=3), rng))

    def test_co2_higher_during_office_hours(self):
        s = next(s for s in load_sensors() if s.type == "co2")
        rng = random.Random(1)
        before = value_for(s, DAY.replace(hour=7, minute=55), rng)
        during = value_for(s, DAY.replace(hour=8), rng)
        self.assertGreater(during, before + 100)

    def test_unknown_type_is_rejected(self):
        s = dataclasses.replace(load_sensors()[0], type="pressure")
        with self.assertRaises(ValueError):
            value_for(s, DAY, random.Random())


class FaultTest(unittest.TestCase):
    def test_behaviour(self):
        self.assertIsNone(Dead().apply(21.0))
        stuck = Stuck()
        self.assertEqual([stuck.apply(v) for v in (21.0, 22.0, 23.0)], [21.0, 21.0, 21.0])
        self.assertEqual(Spike(150).apply(21.0), 150)

    def test_one_fault_per_sensor(self):
        faults = build_faults(dead=["S003"], stuck=["S002"], spike=["S001"])
        self.assertEqual({k: f.name for k, f in faults.items()},
                         {"S003": "dead", "S002": "stuck", "S001": "spike"})
        with self.assertRaises(ValueError):
            build_faults(dead=["S001"], spike=["S001"])


class FormatTest(unittest.TestCase):
    def test_line_protocol(self):
        self.assertEqual(to_line_protocol("S001", 21.3, DAY), "env,sensor_id=S001 value=21.3 1795478400")


if __name__ == "__main__":
    unittest.main()
