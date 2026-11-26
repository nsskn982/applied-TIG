"""Publish live sensor readings to MQTT every few seconds, optionally with faults.

    python simulate_mqtt.py                     # all sensors healthy
    python simulate_mqtt.py --dead S003         # S003 stops publishing -> OFFLINE
    python simulate_mqtt.py --stuck S002        # S002 repeats one value -> Faulty after 30 min
    python simulate_mqtt.py --spike S001        # S001 reports 150 -> Critical
Flags can be combined and repeated, e.g. --dead S003 --dead S004 --spike S001.
"""
from __future__ import annotations

import argparse
import random
import time
from datetime import datetime, timezone

from tig_sim.catalogue import DEFAULT_CATALOGUE, load_sensors
from tig_sim.faults import build_faults
from tig_sim.models import value_for
from tig_sim.publisher import MqttPublisher


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", default="localhost")
    p.add_argument("--port", type=int, default=1883)
    p.add_argument("--interval", type=float, default=5.0, help="seconds between readings")
    p.add_argument("--count", type=int, default=0, help="stop after N rounds (0 = run forever)")
    p.add_argument("--catalogue", default=DEFAULT_CATALOGUE)
    p.add_argument("--dead", action="append", default=[], metavar="SENSOR_ID")
    p.add_argument("--stuck", action="append", default=[], metavar="SENSOR_ID")
    p.add_argument("--spike", action="append", default=[], metavar="SENSOR_ID")
    p.add_argument("--spike-value", type=float, default=150.0)
    return p.parse_args()


def main() -> None:
    args = parse_args()
    sensors = load_sensors(args.catalogue)
    known = {s.sensor_id for s in sensors}
    unknown = set(args.dead + args.stuck + args.spike) - known
    if unknown:
        raise SystemExit(f"Unknown sensor(s): {', '.join(sorted(unknown))}. Known: {', '.join(sorted(known))}")

    faults = build_faults(args.dead, args.stuck, args.spike, args.spike_value)
    for sensor_id, fault in faults.items():
        print(f"fault: {sensor_id} -> {fault.name}")

    rng = random.Random()
    rounds = 0
    with MqttPublisher(args.host, args.port) as publisher:
        print(f"publishing {len(sensors)} sensors to {args.host}:{args.port} every {args.interval}s (Ctrl+C to stop)")
        try:
            while args.count == 0 or rounds < args.count:
                now = datetime.now(timezone.utc)
                shown = []
                for sensor in sensors:
                    value = value_for(sensor, now, rng)
                    if sensor.sensor_id in faults:
                        value = faults[sensor.sensor_id].apply(value)
                    if value is None:
                        shown.append(f"{sensor.sensor_id}=--")
                        continue
                    publisher.publish(sensor.sensor_id, value)
                    shown.append(f"{sensor.sensor_id}={value}")
                print(now.strftime("%H:%M:%S"), " ".join(shown), flush=True)
                rounds += 1
                if args.count == 0 or rounds < args.count:
                    time.sleep(args.interval)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
