#!/bin/bash
# Runs once, on first start (empty volume). The entrypoint has already configured
# the influx CLI with the admin token, so no credentials are needed here.
set -euo pipefail

bucket_id=$(influx bucket list --name "${DOCKER_INFLUXDB_INIT_BUCKET}" --hide-headers | cut -f1)

# Grafana uses InfluxQL, which addresses data as database/retention-policy.
influx v1 dbrp create \
  --db "${INFLUX_V1_DB}" --rp "${INFLUX_V1_RP}" \
  --bucket-id "${bucket_id}" --default

# 24 h of historical readings so the dashboard has something to show before the simulator runs.
influx write --bucket "${DOCKER_INFLUXDB_INIT_BUCKET}" --precision s --file /sample/sensor_data.lp

echo "init.sh: DBRP ${INFLUX_V1_DB}/${INFLUX_V1_RP} -> ${DOCKER_INFLUXDB_INIT_BUCKET}, sample data loaded"
