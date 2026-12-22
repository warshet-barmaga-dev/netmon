"""Poll switches and expose Prometheus metrics. Use --once to print a port table."""
import asyncio
import logging
import os
import sys

import yaml
from prometheus_client import CollectorRegistry, Gauge, start_http_server

from collector.snmp import Creds, mac_table, poll

REGISTRY = CollectorRegistry()
SWITCH_UP = Gauge("switch_up", "SNMP reachable", ["switch"], registry=REGISTRY)
UPTIME = Gauge("switch_uptime_seconds", "Uptime", ["switch"], registry=REGISTRY)
CPU = Gauge("switch_cpu_percent", "CPU 5 min", ["switch"], registry=REGISTRY)
MEMORY = Gauge("switch_memory_used_percent", "Memory used", ["switch"], registry=REGISTRY)
PORT = {
    key: Gauge(f"switch_port_{name}", name, ["switch", "port"], registry=REGISTRY)
    for key, name in {
        "oper_up": "up", "admin_up": "admin_up", "speed_mbps": "speed_mbps",
        "in_octets": "in_octets", "out_octets": "out_octets",
        "in_errors": "in_errors", "out_errors": "out_errors",
    }.items()
}
_seen = {}  # switch -> port names currently exported


def update(switch, data):
    """data=None means the poll failed: drop stale port values."""
    for port in _seen.pop(switch, []):
        for gauge in PORT.values():
            gauge.remove(switch, port)
    for gauge, key in ((CPU, "cpu"), (MEMORY, "memory")):
        if data and data[key] is not None:
            gauge.labels(switch).set(data[key])
        else:
            try:
                gauge.remove(switch)
            except KeyError:
                pass
    SWITCH_UP.labels(switch).set(1 if data else 0)
    if not data:
        return
    UPTIME.labels(switch).set(data["uptime"])
    _seen[switch] = [p["name"] for p in data["ports"]]
    for p in data["ports"]:
        for key, gauge in PORT.items():
            gauge.labels(switch, p["name"]).set(int(p[key]))


async def poll_one(sw, creds):
    try:
        data = await poll(sw["host"], creds, sw.get("port", 161))
    except Exception as exc:  # one bad switch must not stop the others
        logging.warning("%s failed: %s", sw["name"], exc)
        data = None
    update(sw["name"], data)
    return sw["name"], data


async def run(once, macs=False):
    creds = Creds(os.environ["SNMP_USER"], os.environ["SNMP_AUTH_PASS"],
                  os.environ["SNMP_PRIV_PASS"])
    with open(os.getenv("SWITCHES_FILE", "switches.yml")) as f:
        switches = yaml.safe_load(f)["switches"]
    if not once:
        start_http_server(9105, registry=REGISTRY)
    while True:
        results = await asyncio.gather(*(poll_one(s, creds) for s in switches))
        if once:
            for name, data in results:
                print(f"\n{name}: {'UP' if data else 'DOWN'}")
                if data:
                    print(f"  CPU: {data['cpu']}%  Memory: {data['memory']}%")
                for p in (data or {}).get("ports", []):
                    state = "up" if p["oper_up"] else ("down" if p["admin_up"] else "disabled")
                    print(f"  {p['name']:<24}{state:<10}{p['speed_mbps']} Mbps")
            if macs:
                for sw in switches:
                    try:
                        rows, errors = await mac_table(sw["host"], creds, sw.get("port", 161))
                    except Exception as exc:
                        rows, errors = [], [str(exc)]
                    print(f"\n{sw['name']} MAC table ({len(rows)} entries)")
                    for vlan, mac, port in rows:
                        print(f"  {vlan:<6}{mac:<20}{port}")
                    for error in errors:
                        print(f"  ! {error}")
            return
        await asyncio.sleep(int(os.getenv("POLL_SECONDS", "60")))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run("--once" in sys.argv or "--macs" in sys.argv, "--macs" in sys.argv))
