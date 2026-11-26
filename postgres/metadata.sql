-- Sensor metadata. Linked to InfluxDB by sensor_id (the only Influx tag).
-- All per-sensor thresholds live here, so Grafana panels and alert rules stay generic:
-- adding a sensor is one row in config/sensors.csv, with no dashboard or alert edits.

CREATE TABLE sensors (
    sensor_id   text PRIMARY KEY,
    location    text NOT NULL,
    type        text NOT NULL,
    unit        text NOT NULL,
    model       text NOT NULL,
    normal_min  double precision,
    normal_max  double precision,
    warn_max    double precision NOT NULL,   -- value >= warn_max -> Warning
    crit_max    double precision NOT NULL,   -- value >= crit_max -> Critical
    range_min   double precision NOT NULL,   -- outside [range_min, range_max] -> Faulty
    range_max   double precision NOT NULL,
    active      boolean NOT NULL DEFAULT true,
    CHECK (warn_max < crit_max),
    CHECK (range_min < range_max)
);

COPY sensors FROM '/seed/sensors.csv' WITH (FORMAT csv, HEADER true);

-- Grafana unit ids differ from the human-readable units in the catalogue.
CREATE VIEW sensor_display AS
SELECT s.*,
       CASE s.unit
           WHEN 'degC' THEN 'celsius'
           WHEN '%RH'  THEN 'humidity'
           WHEN 'ppm'  THEN 'ppm'
           ELSE 'none'
       END AS grafana_unit
FROM sensors s;
