"""Turn the local, provisioned Grafana artefacts into Grafana Cloud payloads. Pure functions, no I/O.

Why a separate build step?
  * Externally shared ("public") dashboards don't support template variables, and the alert-list panel
    needs a signed-in user. So the repeated Stat panel is expanded into one panel per sensor in the
    catalogue, which keeps the dashboard data-driven: it is regenerated whenever sensors.csv changes.
  * Grafana Cloud assigns its own data source UIDs, so the fixed local UIDs are remapped.
"""
from __future__ import annotations

import copy
import json

LOCAL_INFLUX_UID = "influxdb"
LOCAL_META_UID = "metadata"
STAT_ROW_HEIGHT = 5
MAX_PER_ROW = 6


def _replace_in_targets(panel: dict, old: str, new: str) -> None:
    for target in panel.get("targets", []):
        for key in ("query", "rawSql", "alias"):
            if isinstance(target.get(key), str):
                target[key] = target[key].replace(old, new)


def expand_for_public(dashboard: dict, sensors: list) -> dict:
    """Variable-free copy of the dashboard: one Stat panel per sensor, no alert-list panel."""
    dash = copy.deepcopy(dashboard)
    dash["templating"] = {"list": []}
    dash.pop("id", None)

    template = next(p for p in dash["panels"] if p.get("repeat") == "sensor_id")
    others = [p for p in dash["panels"] if p is not template and p.get("type") != "alertlist"]

    per_row = min(len(sensors), MAX_PER_ROW) or 1
    # Spread the 24 grid columns over the row, e.g. 5 sensors -> widths 5,5,5,5,4.
    widths = [24 // per_row + (1 if col < 24 % per_row else 0) for col in range(per_row)]
    stats = []
    for i, sensor in enumerate(sensors):
        panel = copy.deepcopy(template)
        for key in ("repeat", "repeatDirection", "maxPerRow"):
            panel.pop(key, None)
        panel["id"] = 100 + i
        panel["title"] = f"{sensor.sensor_id} · {sensor.location}"
        _replace_in_targets(panel, "$sensor_id", sensor.sensor_id)
        col = i % per_row
        panel["gridPos"] = {"h": STAT_ROW_HEIGHT, "w": widths[col],
                            "x": sum(widths[:col]), "y": (i // per_row) * STAT_ROW_HEIGHT}
        stats.append(panel)

    rows = -(-len(sensors) // per_row)
    shift = rows * STAT_ROW_HEIGHT - template["gridPos"]["h"]
    for panel in others:
        panel["gridPos"] = dict(panel["gridPos"], y=panel["gridPos"]["y"] + shift)
        # The time series filtered by the variable; without it, it simply shows every sensor.
        _replace_in_targets(panel, ' AND "sensor_id" =~ /^$sensor_id$/', "")
        if panel.get("type") == "table":
            panel["gridPos"]["w"] = 24
    dash["panels"] = stats + others
    return dash


def remap_datasources(obj, influx_uid: str, meta_uid: str, meta_type: str | None = None):
    """Replace the local data source UIDs everywhere (panels, targets, alert queries)."""
    text = json.dumps(obj)
    text = text.replace(f'"uid": "{LOCAL_INFLUX_UID}"', f'"uid": "{influx_uid}"')
    text = text.replace(f'"uid": "{LOCAL_META_UID}"', f'"uid": "{meta_uid}"')
    text = text.replace(f'"datasourceUid": "{LOCAL_INFLUX_UID}"', f'"datasourceUid": "{influx_uid}"')
    text = text.replace(f'"datasourceUid": "{LOCAL_META_UID}"', f'"datasourceUid": "{meta_uid}"')
    if meta_type:
        text = text.replace('"type": "grafana-postgresql-datasource"', f'"type": "{meta_type}"')
    return json.loads(text)


def alert_rules_for_api(groups: list[dict], folder_uid: str) -> list[dict]:
    """File-provisioning rule groups -> bodies for POST /api/v1/provisioning/alert-rules."""
    rules = []
    for group in groups:
        for rule in group["rules"]:
            data = []
            for item in rule["data"]:
                item = copy.deepcopy(item)
                item.setdefault("relativeTimeRange", {"from": 0, "to": 0})
                data.append(item)
            rules.append({
                "uid": rule["uid"], "title": rule["title"], "condition": rule["condition"], "data": data,
                "noDataState": rule.get("noDataState", "NoData"), "execErrState": rule.get("execErrState", "Error"),
                "for": rule.get("for", "0s"), "labels": rule.get("labels", {}),
                "annotations": rule.get("annotations", {}),
                "folderUID": folder_uid, "ruleGroup": group["name"], "orgID": 1,
            })
    return rules
