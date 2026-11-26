"""Regenerate data/sensor_data.lp and data/sensor_data.csv (24 h, 24 Nov 2026 UTC, 5-min steps).

Uses the same catalogue and value models as the live simulator, so history and live data match.
A fixed seed keeps the files reproducible.
"""
from __future__ import annotations

import argparse
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tig_sim.catalogue import DEFAULT_CATALOGUE, load_sensors
from tig_sim.formats import CSV_HEADER, to_csv_row, to_line_protocol
from tig_sim.models import value_for

DATA_DIR = Path(__file__).resolve().parent / "data"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start", default="2026-11-24T00:00:00", help="UTC start time")
    p.add_argument("--hours", type=int, default=24)
    p.add_argument("--step-minutes", type=int, default=5)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--catalogue", default=DEFAULT_CATALOGUE)
    args = p.parse_args()

    sensors = load_sensors(args.catalogue)
    rng = random.Random(args.seed)
    start = datetime.fromisoformat(args.start).replace(tzinfo=timezone.utc)
    steps = args.hours * 60 // args.step_minutes

    lp_lines, csv_lines = [], [CSV_HEADER]
    for i in range(steps):
        ts = start + timedelta(minutes=i * args.step_minutes)
        for sensor in sensors:
            value = value_for(sensor, ts, rng)
            lp_lines.append(to_line_protocol(sensor.sensor_id, value, ts))
            csv_lines.append(to_csv_row(sensor.sensor_id, value, ts))

    DATA_DIR.mkdir(exist_ok=True)
    # newline="\n": the .lp file is read inside a Linux container.
    with open(DATA_DIR / "sensor_data.lp", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lp_lines) + "\n")
    with open(DATA_DIR / "sensor_data.csv", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(csv_lines) + "\n")
    print(f"wrote {len(lp_lines)} points for {len(sensors)} sensors to {DATA_DIR}")


if __name__ == "__main__":
    main()
