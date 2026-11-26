"""Publish the dashboard and alert rules to Grafana Cloud (safe to run more than once).

    python cloud/grafana_cloud_publish.py --dry-run   # only write cloud/build/*.json, no network
    python cloud/grafana_cloud_publish.py             # upload to GRAFANA_CLOUD_URL

Grafana Cloud can't read provisioning files, so this script sends the same artefacts through the
HTTP API: grafana/dashboards/sensors.json (expanded for public sharing, see dashboard_build.py)
and grafana/provisioning/alerting/*.yml. The two data sources must exist first (README).
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.parse

import yaml

from cloud_common import CLOUD_DIR, REPO_DIR, HttpError, load_env, request, require
from dashboard_build import alert_rules_for_api, expand_for_public, remap_datasources

sys.path.insert(0, str(REPO_DIR))
from tig_sim.catalogue import load_sensors  # noqa: E402  (shared catalogue)

FOLDER_TITLE = "Sensors"
BUILD_DIR = CLOUD_DIR / "build"


def load_local_artefacts() -> tuple[dict, list[dict]]:
    dashboard = json.loads((REPO_DIR / "grafana" / "dashboards" / "sensors.json").read_text(encoding="utf-8"))
    groups = []
    for path in sorted((REPO_DIR / "grafana" / "provisioning" / "alerting").glob("*.yml")):
        groups += yaml.safe_load(path.read_text(encoding="utf-8"))["groups"]
    return dashboard, groups


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dry-run", action="store_true", help="build the JSON payloads without uploading")
    args = p.parse_args()

    dashboard, groups = load_local_artefacts()
    public = expand_for_public(dashboard, load_sensors())
    BUILD_DIR.mkdir(exist_ok=True)

    if args.dry_run:
        rules = alert_rules_for_api(groups, folder_uid="FOLDER_UID")
        (BUILD_DIR / "dashboard.json").write_text(json.dumps(public, indent=2), encoding="utf-8")
        (BUILD_DIR / "alert-rules.json").write_text(json.dumps(rules, indent=2), encoding="utf-8")
        print(f"dry run: {len(public['panels'])} panels, {len(rules)} alert rules -> {BUILD_DIR}")
        return

    env = load_env()
    base, token, influx_name, meta_name = require(
        env, "GRAFANA_CLOUD_URL", "GRAFANA_CLOUD_TOKEN", "GRAFANA_CLOUD_INFLUX_DS", "GRAFANA_CLOUD_META_DS")
    base = base.rstrip("/")
    auth = f"Bearer {token}"
    q = urllib.parse.quote

    def datasource(name: str) -> dict:
        try:
            return request("GET", f"{base}/api/datasources/name/{q(name)}", auth)
        except HttpError as e:
            raise SystemExit(f"Data source {name!r} not found in Grafana Cloud ({e.status}). Create it first (README).")

    influx, meta = datasource(influx_name), datasource(meta_name)
    print(f"datasources  {influx_name} -> {influx['uid']}, {meta_name} -> {meta['uid']}")

    folders = request("GET", f"{base}/api/folders", auth)
    folder = next((f for f in folders if f["title"] == FOLDER_TITLE), None) \
        or request("POST", f"{base}/api/folders", auth, {"title": FOLDER_TITLE})
    print(f"folder       {FOLDER_TITLE} ({folder['uid']})")

    public = remap_datasources(public, influx["uid"], meta["uid"], meta["type"])
    result = request("POST", f"{base}/api/dashboards/db", auth,
                     {"dashboard": public, "folderUid": folder["uid"], "overwrite": True,
                      "message": "Published by cloud/grafana_cloud_publish.py"})
    print(f"dashboard    {base}{result['url']}")

    rules = remap_datasources(alert_rules_for_api(groups, folder["uid"]), influx["uid"], meta["uid"])
    # Without this header the rules would be locked against edits in the Grafana Cloud UI.
    headers = {"X-Disable-Provenance": "true"}
    for rule in rules:
        url = f"{base}/api/v1/provisioning/alert-rules"
        try:
            request("GET", f"{url}/{rule['uid']}", auth)
            request("PUT", f"{url}/{rule['uid']}", auth, rule, extra_headers=headers)
            action = "updated"
        except HttpError as e:
            if e.status != 404:
                raise
            request("POST", url, auth, rule, extra_headers=headers)
            action = "created"
        print(f"alert rule   {rule['title']}: {action}")

    (BUILD_DIR / "dashboard.json").write_text(json.dumps(public, indent=2), encoding="utf-8")
    print("\nNext: open the dashboard -> Share -> Share externally -> 'Anyone with the link',")
    print("then paste that link into site/config.js (GRAFANA_PUBLIC_URL).")


if __name__ == "__main__":
    main()
