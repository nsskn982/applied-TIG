# applied-TIG

A **TIG stack** (Telegraf → InfluxDB → Grafana) for sensor monitoring. Sensor metadata lives in a separate
PostgreSQL database, and Grafana shows each sensor's status as **OK, Warning, Critical, Offline or Faulty**.
All the logic uses InfluxQL, panel thresholds, value mappings and Grafana alert rules: **no Flux**.

```
simulate_mqtt.py ──MQTT──> Mosquitto ──> Telegraf ──> InfluxDB 2.7 ──┐
                                                                     ├──> Grafana
                config/sensors.csv ──> PostgreSQL (metadata) ────────┘
```

The two databases are linked by `sensor_id`, the only tag in InfluxDB.

## Quick start

```bash
docker compose up -d                 # first start loads 24 h of sample data (24 Nov 2026)
docker compose ps                    # all services running; influxdb + postgres "healthy"
pip install -r requirements.txt      # paho-mqtt
python simulate_mqtt.py              # live readings every 5 s
```

Open <http://localhost:3000> (admin / admin). The home dashboard is **Sensors → Sensor status**.
Use its *Sample day (24 Nov 2026)* link to see the historical data.

| Service | URL / port | Credentials (in `.env`) |
|---|---|---|
| Grafana | http://localhost:3000 | admin / admin |
| InfluxDB | http://localhost:8086 | org `lab`, bucket `sensors`, token `my-super-secret-token` |
| PostgreSQL | localhost:5432 | db `meta`, postgres / pass |
| Mosquitto | localhost:1883 | anonymous |

Reset everything: `docker compose down -v`.

## Project layout

Each service owns one folder with its `compose.yml` and config. The root `docker-compose.yml` only
`include`s them, so a layer can be swapped or scaled without touching the others.

```
.env                          # all credentials + pinned image versions (single source)
docker-compose.yml            # includes the five service files below
config/sensors.csv            # sensor catalogue: read by PostgreSQL AND the simulator
data/sensor_data.{lp,csv}     # 24 h sample data, 5-min steps (generated)
mosquitto/                    # compose.yml, mosquitto.conf
telegraf/                     # compose.yml, telegraf.conf (agent) + telegraf.d/ (one file per plugin)
influxdb/                     # compose.yml, init/init.sh (DBRP mapping + sample data)
postgres/                     # compose.yml, metadata.sql (schema + COPY from the catalogue)
grafana/
  provisioning/datasources/   # InfluxDB (InfluxQL) + Metadata (PostgreSQL), fixed uids
  provisioning/dashboards/    # dashboard provider
  provisioning/alerting/      # critical.yml, offline.yml, faulty.yml
  dashboards/sensors.json     # the dashboard
tig_sim/                      # Python package used by both CLIs
  catalogue.py                #   loads config/sensors.csv
  models.py                   #   healthy behaviour, one model per sensor type (registry)
  faults.py                   #   dead / stuck / spike
  formats.py                  #   line protocol + CSV encoders
  publisher.py                #   MQTT (the only module that needs paho-mqtt)
cloud/                        # optional: Grafana Cloud / InfluxDB Cloud ("cloud" profile + scripts)
site/                         # GitHub Pages site (deployed by .github/workflows/pages.yml)
simulate_mqtt.py              # CLI: live data + fault injection
generate_sample_data.py       # CLI: rebuild data/sensor_data.*
tests/                        # python -m unittest discover tests
```

## Example data

A fictional building with two labs and a server room. Measurement `env`, tag `sensor_id`, field `value`.

| sensor_id | location | type | unit | normal | warn | crit | valid range |
|---|---|---|---|---|---|---|---|
| S001 | Lab A | temperature | degC | 19.5–22.5 | ≥ 26 | ≥ 30 | −40…80 (DHT22) |
| S002 | Lab A | humidity | %RH | 39–51 | ≥ 60 | ≥ 70 | 0…100 (DHT22) |
| S003 | Lab B | temperature | degC | 18.3–20.7 | ≥ 26 | ≥ 30 | −40…80 (DHT22) |
| S004 | Server Room | temperature | degC | 23.2–24.8 | ≥ 26 | ≥ 30 | −40…80 (DHT22) |
| S005 | Lab B | co2 | ppm | 420–930 | ≥ 1000 | ≥ 1500 | 0…5000 (MH-Z19B) |

Temperature and humidity follow a daily sine wave that peaks around 15:00 UTC. CO2 rises by 150 ppm from 08:00 to 18:00.
MQTT topic: `sensors/<sensor_id>/data`, payload `{"sensor_id": "S001", "value": 21.3}`.

## How the status logic works

Every per-sensor number lives in PostgreSQL, so **no panel or alert rule mentions a specific sensor**.

| Status | Rule | Where |
|---|---|---|
| OK | value < `warn_max` | Stat panel: base colour green |
| Warning | value ≥ `warn_max` | Stat panel: yellow |
| Critical | value ≥ `crit_max` | Stat panel: red + alert rule **Sensor critical** |
| Offline | no data for 5 min | Stat panel: value mapping *null* → grey "OFFLINE" + alert rule **Sensor offline** |
| Faulty | outside `range_min`…`range_max`, or unchanged for 30 min | Alert rules **Sensor faulty (out of range)** and **(stuck)** |

**Dashboard.** One Stat panel is repeated for each value of the `$sensor_id` variable, which comes from PostgreSQL.
Each copy runs two queries:
- **A** (InfluxQL) gets the last value in the last 5 min.
- **B** (SQL) gets that sensor's `warn_max` and `crit_max`.

The *Config from query results* transformation turns `warn_max` and `crit_max` into the field's **min/max**. The
thresholds are in **percentage** mode (0 % yellow, 100 % red), so they land exactly on each sensor's own limits.

**Alerts.** Each status is one **multi-dimensional** rule, not one rule per sensor. InfluxDB returns one
series per `sensor_id`, PostgreSQL returns one threshold row per `sensor_id`, and a Math expression
(`$B >= $C`) pairs them by the `sensor_id` label. The Offline rule looks back 24 h with
`count() … fill(0)`, so a silent sensor still has a series that drops to 0. A sensor that has been silent
for more than 24 h drops out of the window. Alerts show in the dashboard's *Active alerts* panel and under
*Alerting → Alert rules*. No contact point is set up, so nothing is sent anywhere.

**Adding a sensor** means adding a row to `config/sensors.csv` (and to the live table if Postgres is already
initialised). If it's a new sensor *type*, also register a value model in `tig_sim/models.py`. Dashboards and
alerts pick it up automatically.

## Fault simulation

```bash
python simulate_mqtt.py --dead S003     # stops publishing  -> OFFLINE within ~5 min
python simulate_mqtt.py --spike S001    # writes 150        -> red / Critical (and Faulty: > 80 degC)
python simulate_mqtt.py --stuck S002    # constant value    -> Faulty after 30 min
python simulate_mqtt.py --dead S003 --spike S001 --spike-value 32   # combine; 32 = Critical but in range
```

## Verify

```bash
docker compose logs influxdb | grep -i error    # should be empty
python -m unittest discover tests               # simulator unit tests, no Docker needed
```

- **Explore → InfluxDB:** `SELECT mean("value") FROM "env" WHERE $timeFilter GROUP BY time(5m), "sensor_id"`
  returns 5 series for 24 Nov 2026, and live data for the last 15 min.
- **Explore → Metadata:** `SELECT * FROM sensors` returns 5 rows.

## Scaling path

This repo is stage 0: a single host and a single Compose project. The design is meant to grow without being redone.

| Stage | When | Change |
|---|---|---|
| 1 | Hundreds to thousands of sensors | Telegraf `basicstats` aggregator writes 5-min rollups to a second long-retention bucket (downsampling without Flux). Set `INFLUX_RETENTION` (e.g. `30d`). Grafana keeps its own state in Postgres instead of SQLite. |
| 2 | Many hosts or sites | MQTT v5 shared subscription `$share/telegraf/sensors/+/data` (see `telegraf.d/input_mqtt.conf`), then `docker compose up --scale telegraf=3`. Edge Telegraf agents at each site forward to central ones. 2+ Grafana replicas with unified-alerting HA (`ha_peers`). |
| 3 | Beyond one InfluxDB node | InfluxDB 2 OSS doesn't cluster. Shard by site or bucket, duplicate the output block for a redundant copy, or move to InfluxDB 3, which still speaks InfluxQL. Add Kafka or NATS in front of Telegraf for replay. |

Cardinality stays low by design: `sensor_id` is the only tag, and descriptive attributes stay in PostgreSQL.

## Public dashboard (Grafana Cloud + GitHub Pages)

GitHub Pages only hosts static files, so Grafana itself runs on **Grafana Cloud**. The Pages site
(`site/`) presents the project and links to the public dashboard.

```
your PC:  simulator → Mosquitto → telegraf ──────────→ local InfluxDB → local Grafana
                                └→ telegraf-cloud ───→ InfluxDB Cloud ──┐
          PostgreSQL ← pdc-agent (outbound tunnel) ←────────────────────┤
                                                                         Grafana Cloud → public link
GitHub Pages (site/) ─────────────── "Open the live dashboard" ─────────┘
```

Only the readings are copied to the cloud. PostgreSQL stays on your PC, and Grafana Cloud reaches it
through the *Private Data Source Connect* agent, an outbound tunnel with no open ports. The dashboard is
live while your stack and simulator are running.

**One-time setup** (free plans of both services are enough):

1. **Accounts.** Sign up at [InfluxDB Cloud](https://cloud2.influxdata.com/signup) and
   [Grafana Cloud](https://grafana.com/auth/sign-up).
2. **Secrets file.** Copy `cloud/.env.cloud.example` to `cloud/.env.cloud` (it's git-ignored) and fill in
   the InfluxDB Cloud URL, an API token and your organisation.
3. **InfluxDB Cloud.** This creates the bucket and DBRP mapping and loads the sample day:
   ```bash
   python cloud/influx_cloud_setup.py
   ```
4. **Private Data Source Connect.** In Grafana Cloud, go to *Connections → Private data source connections →
   Add new*. Copy the token, cluster and hosted-Grafana ID into `cloud/.env.cloud`. Then start the cloud
   services (`telegraf-cloud` and `pdc-agent`):
   ```bash
   docker compose --profile cloud up -d
   ```
5. **Data sources in Grafana Cloud** (*Connections → Data sources → Add*):
   - **InfluxDB Cloud:** type *InfluxDB*, query language *InfluxQL*, URL = your InfluxDB Cloud URL, custom
     HTTP header `Authorization` = `Token <your token>`, database `sensors`, HTTP method `GET`.
   - **Metadata:** type *PostgreSQL*, host `postgres:5432`, database `meta`, user `postgres`, password `pass`,
     TLS *disable*, and under *Private data source connect* pick your network.
6. **Publish the dashboard and alert rules.** Create a service account with role *Admin* and a token, put it
   and your stack URL into `cloud/.env.cloud`, then run:
   ```bash
   python cloud/grafana_cloud_publish.py      # --dry-run builds the JSON without uploading
   ```
   This generates a variable-free copy of the dashboard (one tile per sensor in `config/sensors.csv`),
   because externally shared dashboards don't support template variables.
7. **Share it.** Open the dashboard, then *Share → Share externally → Anyone with the link*. Copy the
   link into `site/config.js` (`grafanaPublicUrl`).
8. **GitHub Pages.** In the repository, go to *Settings → Pages → Source: GitHub Actions*, then commit and
   push. `.github/workflows/pages.yml` publishes the site and the report to
   `https://nsskn982.github.io/applied-TIG/`.

**Notes**
- Anyone with the link can see the readings and metadata, so don't share real sensitive data.
- Grafana Cloud normally blocks embedding in other sites (`X-Frame-Options: deny`), so the site links to
  the dashboard. If your plan allows embedding, set `embed: true` in `site/config.js`.
- The free InfluxDB Cloud plan keeps 30 days of data, so the 24 Nov sample day expires after that.
- Steps 6–7 were tested against a local Grafana 11.3 standing in for Grafana Cloud: the publish
  completed, all four alert rules were healthy, and the shared dashboard served InfluxDB and PostgreSQL
  data to anonymous viewers. The real Grafana Cloud and InfluxDB Cloud accounts were not tested. In
  particular, check that the Offline rule's `moving_average(... fill(0))` is supported by InfluxDB
  Cloud's InfluxQL.

## Report

A written report (design rationale, scalability, modularity, verification results, Harvard references)
is in [docs/report/](docs/report/). Build it with TeX Live or MiKTeX:

```bash
cd docs/report && latexmk -pdf report.tex    # pdfLaTeX + biber -> report.pdf
```

## Notes

- Local-demo credentials only; they all live in `.env`.
- Image versions are pinned in `.env`.
- `influxdb/init/init.sh` and `metadata.sql` run only on the first start (empty volumes). Run `docker compose down -v` to re-run them.
