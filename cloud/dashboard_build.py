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
MAX_PER_ROW = 6


def _replace_in_targets(panel: dict, old: str, new: str) -> None:
    for target in panel.get("targets", []):
        for key in ("query", "rawSql", "alias"):
            if isinstance(target.get(key), str):
                target[key] = target[key].replace(old, new)


def _expand_repeat(template: dict, sensors: list, y: int) -> tuple[list[dict], int]:
    """One copy of a repeated panel per sensor, laid out like Grafana does. Returns (panels, height)."""
    per_row = min(len(sensors), template.get("maxPerRow") or MAX_PER_ROW) or 1
    # Spread the 24 grid columns over a row, e.g. 5 per row -> widths 5,5,5,5,4.
    widths = [24 // per_row + (1 if col < 24 % per_row else 0) for col in range(per_row)]
    h = template["gridPos"]["h"]
    copies = []
    for i, sensor in enumerate(sensors):
        panel = copy.deepcopy(template)
        for key in ("repeat", "repeatDirection", "maxPerRow"):
            panel.pop(key, None)
        panel["id"] = template["id"] * 100 + i
        panel["title"] = f"{sensor.sensor_id} · {sensor.location}"
        _replace_in_targets(panel, "$sensor_id", sensor.sensor_id)
        col = i % per_row
        # In a partly filled last row, widen the panels so the row is still full.
        in_row = min(per_row, len(sensors) - (i - col))
        row_widths = widths if in_row == per_row else \
            [24 // in_row + (1 if c < 24 % in_row else 0) for c in range(in_row)]
        panel["gridPos"] = {"h": h, "w": row_widths[col], "x": sum(row_widths[:col]),
                            "y": y + (i // per_row) * h}
        copies.append(panel)
    rows = -(-len(sensors) // per_row)
    return copies, rows * h


def expand_for_public(dashboard: dict, sensors: list) -> dict:
    """Variable-free copy of the dashboard for external sharing.

    Every panel repeated over $sensor_id becomes one panel per sensor in the catalogue; panels below
    move down to make room. The alert-list panel is dropped (it needs a signed-in user) and a panel
    beside it on the same row is widened into the gap.
    """
    dash = copy.deepcopy(dashboard)
    dash["templating"] = {"list": []}
    dash.pop("id", None)

    panels = sorted(dash["panels"], key=lambda p: (p["gridPos"]["y"], p["gridPos"]["x"]))
    dropped = [p["gridPos"] for p in panels if p.get("type") == "alertlist"]
    out, shift = [], 0
    for panel in panels:
        if panel.get("type") == "alertlist":
            continue
        pos = dict(panel["gridPos"], y=panel["gridPos"]["y"] + shift)
        if panel.get("repeat") == "sensor_id":
            copies, height = _expand_repeat(panel, sensors, pos["y"])
            out += copies
            shift += height - panel["gridPos"]["h"]
            continue
        for gap in dropped:
            if gap["y"] == panel["gridPos"]["y"] and pos["x"] + pos["w"] == gap["x"]:
                pos["w"] += gap["w"]
        panel["gridPos"] = pos
        # Panels filtered by the variable simply show every sensor.
        _replace_in_targets(panel, ' AND "sensor_id" =~ /^$sensor_id$/', "")
        out.append(panel)
    dash["panels"] = out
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
