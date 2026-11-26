# CLAUDE.md — TIG Stack Sensor Monitoring

## Goal
Build a working **TIG stack** (Telegraf → InfluxDB → Grafana) that collects sensor
readings, stores sensor metadata in a separate relational DB, and shows each sensor's
status in Grafana: **OK, Warning, Critical, Offline, Faulty**.

**No Flux.** Use Grafana's InfluxQL query builder, panel thresholds, value mappings and
alert rules for all the logic.

## Architecture
```
simulate_mqtt.py ──MQTT──> Mosquitto ──> Telegraf ──> InfluxDB 2.7 ──┐
                                                                     ├──> Grafana
                config/sensors.csv ──> PostgreSQL ───────────────────┘
```
Everything runs in Docker Compose. The two databases are linked by `sensor_id`.

## Design principles
- **Data-driven:** every per-sensor value (thresholds, ranges) lives in PostgreSQL. Panels and
  alert rules must stay generic: never hard-code a sensor id or a threshold in Grafana.
- **One catalogue:** `config/sensors.csv` is read by PostgreSQL (`COPY`) *and* by `tig_sim`.
- **Modular:** each service owns its folder (`compose.yml` + config); the root compose file only
  `include`s them. Telegraf plugins are one file each in `telegraf.d/`; alert rules are one file per status.
- **Repeated panels, multi-dimensional alerts:** one Stat panel repeated over `$sensor_id`;
  one alert rule per status, joined to PostgreSQL thresholds by the `sensor_id` label.
- **Low cardinality:** `sensor_id` is the only InfluxDB tag.

## Project layout
See README.md → "Project layout". Key paths:
`.env`, `docker-compose.yml`, `{mosquitto,telegraf,influxdb,postgres,grafana}/compose.yml`,
`config/sensors.csv`, `postgres/metadata.sql`, `influxdb/init/init.sh`,
`grafana/provisioning/{datasources,dashboards,alerting}/`, `grafana/dashboards/sensors.json`,
`tig_sim/` (catalogue, models, faults, formats, publisher), `simulate_mqtt.py`, `generate_sample_data.py`, `tests/`.

Public deployment (optional): `cloud/` holds the "cloud" Compose profile (telegraf-cloud → InfluxDB Cloud,
pdc-agent → Grafana Cloud tunnel to the local Postgres) and two scripts. `cloud/grafana_cloud_publish.py`
uploads the *same* dashboard and alert files via the Grafana HTTP API; `cloud/dashboard_build.py` expands
the repeated panel because externally shared dashboards can't use variables. `site/` is the GitHub Pages
site, deployed by `.github/workflows/pages.yml`. Real cloud secrets go only in `cloud/.env.cloud` (git-ignored).

## Example data
| sensor_id | location | type | unit | normal | warn | crit |
|---|---|---|---|---|---|---|
| S001 | Lab A | temperature | degC | 19.5–22.5 | ≥ 26 | ≥ 30 |
| S002 | Lab A | humidity | %RH | 39–51 | ≥ 60 | ≥ 70 |
| S003 | Lab B | temperature | degC | 18.3–20.7 | ≥ 26 | ≥ 30 |
| S004 | Server Room | temperature | degC | 23.2–24.8 | ≥ 26 | ≥ 30 |
| S005 | Lab B | co2 | ppm | 420–930 | ≥ 1000 | ≥ 1500 |

- Temperature and humidity follow a daily sine wave (peak ~15:00 UTC); CO2 is +150 ppm from 08:00 to 18:00.
- Measurement: `env`, tag: `sensor_id`, field: `value`. Sample data: 24 Nov 2026 UTC, 5-min steps.
- MQTT topic `sensors/<sensor_id>/data`, JSON payload `{"sensor_id": "S001", "value": 21.3}`.

## Fixed settings (all in `.env`)
| Item | Value |
|---|---|
| InfluxDB org / bucket / token | `lab` / `sensors` / `my-super-secret-token` |
| InfluxQL DB / RP | `sensors` / `autogen` (created in `init.sh`) |
| PostgreSQL | db `meta`, user `postgres`, password `pass` |
| Grafana | http://localhost:3000, admin / admin |
| Ports | 1883 MQTT, 8086 InfluxDB, 5432 Postgres, 3000 Grafana |

Datasource provisioning expands `${VAR}` from the container env (that's how secrets reach it).
Alerting provisioning does **not** expand env vars: write `$timeFilter`, `$B` there as-is (verified on Grafana 11.3).

## Status rules
| Status | Rule | Grafana implementation |
|---|---|---|
| OK | value below warn | Threshold base = green |
| Warning | value ≥ warn | Percentage threshold 0 % (min = warn_max from PG) yellow |
| Critical | value ≥ crit | Percentage threshold 100 % (max = crit_max from PG) red + alert rule |
| Offline | no data for 5 min | Value mapping *null* → "OFFLINE" grey; alert on 5-min moving count = 0 |
| Faulty | outside sensor range (DHT22: −40…80 °C, 0…100 %RH; MH-Z19B: 0…5000 ppm) or unchanged for 30 min | Alert rules (range vs PG, spread = 0) |

## Tasks
1. [x] Compose file, Telegraf, Mosquitto, InfluxDB init, Grafana datasources, sample data.
2. [x] `warn_max`, `crit_max`, `range_min`, `range_max` in the catalogue / `metadata.sql`.
3. [x] Provisioned dashboard: time series by `sensor_id`, metadata table, repeated Stat panel, alert list.
4. [x] Alert rules: Critical, Offline, Faulty (range + stuck).
5. [x] Fault simulation: `--dead`, `--stuck`, `--spike` in `simulate_mqtt.py`.
6. [x] README.

## How to verify
```bash
docker compose up -d
docker compose ps                               # all services running
docker compose logs influxdb | grep -i error    # should be empty
python -m unittest discover tests
python simulate_mqtt.py                         # needs: pip install -r requirements.txt
```
- Explore → InfluxDB: `SELECT mean("value") FROM "env" WHERE $timeFilter GROUP BY time(5m), "sensor_id"`
  returns 5 series for 24 Nov 2026, and live data for the last 15 min.
- Explore → Metadata: `SELECT * FROM sensors` returns 5 rows.
- `--dead S003` → S003 shows OFFLINE within 5 min. `--spike S001` → S001 turns red.
- Reset everything: `docker compose down -v`.

## Conventions
- Keep it simple: this is a university demo, not production.
- Pin image versions (no `latest`), in `.env`.
- Comment configs briefly; explain *why*, not *what*.
