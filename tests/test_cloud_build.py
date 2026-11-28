"""Offline tests for the Grafana Cloud payload builder. Run with: python -m unittest discover tests"""
import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "cloud"))

import yaml  # noqa: E402

from dashboard_build import alert_rules_for_api, expand_for_public, remap_datasources  # noqa: E402
from tig_sim.catalogue import load_sensors  # noqa: E402


def local_dashboard():
    return json.loads((REPO / "grafana" / "dashboards" / "sensors.json").read_text(encoding="utf-8"))


class ExpandForPublicTest(unittest.TestCase):
    def setUp(self):
        self.sensors = load_sensors()
        self.public = expand_for_public(local_dashboard(), self.sensors)

    def test_no_variables_left(self):
        text = json.dumps(self.public)
        self.assertEqual(self.public["templating"]["list"], [])
        self.assertNotIn("$sensor_id", text)
        self.assertIn("$tag_sensor_id", text)  # alias pattern of the time series must survive

    def test_every_repeated_panel_becomes_one_panel_per_sensor(self):
        repeated = [p for p in local_dashboard()["panels"] if p.get("repeat") == "sensor_id"]
        self.assertGreaterEqual(len(repeated), 2)  # status tiles and per-sensor trends
        for template in repeated:
            copies = [p for p in self.public["panels"] if p["id"] // 100 == template["id"]]
            self.assertEqual(len(copies), len(self.sensors), template["type"])
            for panel, sensor in zip(copies, self.sensors):
                self.assertNotIn("repeat", panel)
                self.assertEqual(panel["type"], template["type"])
                self.assertIn(f"'{sensor.sensor_id}'", panel["targets"][0]["query"])
                self.assertIn(f"'{sensor.sensor_id}'", panel["targets"][1]["rawSql"])

    def test_rows_are_full_width(self):
        rows = {}
        for p in self.public["panels"]:
            g = p["gridPos"]
            rows.setdefault(g["y"], 0)
            rows[g["y"]] += g["w"]
        for y, width in rows.items():
            self.assertEqual(width, 24, f"row at y={y} is {width} columns wide")

    def test_alert_list_removed_and_layout_does_not_overlap(self):
        self.assertFalse([p for p in self.public["panels"] if p["type"] == "alertlist"])
        cells = set()
        for p in self.public["panels"]:
            g = p["gridPos"]
            for x in range(g["x"], g["x"] + g["w"]):
                for y in range(g["y"], g["y"] + g["h"]):
                    self.assertNotIn((x, y), cells, f"panel {p['id']} overlaps")
                    cells.add((x, y))

    def test_original_untouched(self):
        original = local_dashboard()
        expand_for_public(original, self.sensors)
        self.assertEqual(original, local_dashboard())


class RemapAndRulesTest(unittest.TestCase):
    def test_remap_datasource_uids(self):
        public = remap_datasources(expand_for_public(local_dashboard(), load_sensors()), "abc", "xyz")
        text = json.dumps(public)
        self.assertNotIn('"uid": "influxdb"', text)
        self.assertNotIn('"uid": "metadata"', text)
        self.assertIn('"uid": "abc"', text)
        self.assertIn('"uid": "xyz"', text)

    def test_alert_rules_payload(self):
        groups = []
        for path in sorted((REPO / "grafana" / "provisioning" / "alerting").glob("*.yml")):
            groups += yaml.safe_load(path.read_text(encoding="utf-8"))["groups"]
        rules = alert_rules_for_api(groups, "F1")
        self.assertEqual({r["uid"] for r in rules},
                         {"sensor-critical", "sensor-offline", "sensor-out-of-range", "sensor-stuck"})
        for r in rules:
            self.assertEqual(r["folderUID"], "F1")
            self.assertTrue(all("relativeTimeRange" in d for d in r["data"]))


if __name__ == "__main__":
    unittest.main()
