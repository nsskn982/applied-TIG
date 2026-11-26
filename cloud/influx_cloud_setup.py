"""Prepare InfluxDB Cloud for the public dashboard (safe to run more than once).

    python cloud/influx_cloud_setup.py              # bucket + DBRP mapping + 24 h sample data
    python cloud/influx_cloud_setup.py --no-sample  # skip the sample data

Mirrors influxdb/init/init.sh: Grafana queries InfluxQL, so the bucket needs a DBRP mapping.
Reads INFLUX_CLOUD_* from cloud/.env.cloud.
"""
from __future__ import annotations

import argparse
import urllib.parse

from cloud_common import REPO_DIR, HttpError, load_env, request, require

DB, RP = "sensors", "autogen"
FREE_PLAN_RETENTION_S = 30 * 24 * 3600  # free plan maximum; paid plans may use 0 (forever)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--no-sample", action="store_true", help="don't write data/sensor_data.lp")
    args = p.parse_args()

    env = load_env()
    url, token, org, bucket = require(env, "INFLUX_CLOUD_URL", "INFLUX_CLOUD_TOKEN", "INFLUX_CLOUD_ORG", "INFLUX_CLOUD_BUCKET")
    url = url.rstrip("/")
    auth = f"Token {token}"
    q = urllib.parse.quote

    # Organisation: accept a name or an ID.
    orgs = request("GET", f"{url}/api/v2/orgs?org={q(org)}", auth)["orgs"]
    if not orgs:
        raise SystemExit(f"Organisation {org!r} not found")
    org_id = orgs[0]["id"]

    # Bucket
    found = request("GET", f"{url}/api/v2/buckets?orgID={org_id}&name={q(bucket)}", auth)["buckets"]
    if found:
        bucket_id = found[0]["id"]
        print(f"bucket   {bucket}: exists ({bucket_id})")
    else:
        created = request("POST", f"{url}/api/v2/buckets", auth, {
            "orgID": org_id, "name": bucket,
            "retentionRules": [{"type": "expire", "everySeconds": FREE_PLAN_RETENTION_S}]})
        bucket_id = created["id"]
        print(f"bucket   {bucket}: created ({bucket_id}, 30-day retention)")

    # DBRP mapping for InfluxQL
    dbrps = request("GET", f"{url}/api/v2/dbrps?orgID={org_id}&db={DB}", auth).get("content", [])
    if any(d["bucketID"] == bucket_id and not d.get("virtual") for d in dbrps):
        print(f"dbrp     {DB}/{RP}: exists")
    else:
        try:
            request("POST", f"{url}/api/v2/dbrps", auth, {
                "orgID": org_id, "bucketID": bucket_id, "database": DB, "retention_policy": RP, "default": True})
            print(f"dbrp     {DB}/{RP}: created")
        except HttpError as e:
            # Some cloud plans create a virtual mapping per bucket automatically.
            print(f"dbrp     {DB}/{RP}: not created ({e}); relying on the bucket's automatic mapping")

    # Sample data
    if not args.no_sample:
        lp = (REPO_DIR / "data" / "sensor_data.lp").read_text(encoding="utf-8")
        request("POST", f"{url}/api/v2/write?orgID={org_id}&bucket={q(bucket)}&precision=s", auth, lp,
                content_type="text/plain; charset=utf-8")
        print(f"sample   wrote {lp.count(chr(10))} points (24 Nov 2026; expires with the 30-day retention)")

    # Check that InfluxQL sees the data, exactly as Grafana will query it
    query = 'SELECT count("value") FROM "env" GROUP BY "sensor_id"'
    result = request("GET", f"{url}/query?db={DB}&q={q(query)}", auth)
    series = result["results"][0].get("series", [])
    print(f"influxql {len(series)} sensor series visible: "
          + ", ".join(f"{s['tags']['sensor_id']}={s['values'][0][1]}" for s in series))


if __name__ == "__main__":
    main()
