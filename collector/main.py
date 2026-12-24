"""Poll switches and expose Prometheus metrics. Use --once to print a port table."""
import asyncio
import json
import logging
import os
import sys

import yaml
from prometheus_client import CollectorRegistry, Gauge, start_http_server

from collector.cisco import join_ips
from collector.snmp import Creds, arp_table, mac_table, poll, sdwan_health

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
MAC = Gauge("switch_mac_info", "MAC seen on a port",
            ["switch", "vlan", "mac", "port", "ip", "link"], registry=REGISTRY)
FORTIGATE_OIDS = {
    "cpu": "1.3.6.1.4.1.12356.101.4.1.3",       # fgSysCpuUsage
    "memory": "1.3.6.1.4.1.12356.101.4.1.4",    # fgSysMemUsage
    "sessions": "1.3.6.1.4.1.12356.101.4.1.8",  # fgSysSesCount
}
FG_UP = Gauge("fortigate_up", "SNMP reachable", registry=REGISTRY)
FG = {key: Gauge(name, name, ["device"], registry=REGISTRY) for key, name in {
    "uptime": "fortigate_uptime_seconds", "cpu": "fortigate_cpu_percent",
    "memory": "fortigate_memory_used_percent", "sessions": "fortigate_sessions"}.items()}
FG_PORT = {key: Gauge(f"fortigate_port_{key}", key, ["port"], registry=REGISTRY)
           for key in ("up", "admin_up", "in_octets", "out_octets", "in_errors", "out_errors")}
FG_WAN = Gauge("fortigate_wan_up", "Internet interface link", ["port"], registry=REGISTRY)
SDWAN = {key: Gauge(f"fortigate_sdwan_{key}", key, ["port", "check"], registry=REGISTRY)
         for key in ("up", "latency_ms", "jitter_ms", "loss_percent")}
BACKUP_OK = Gauge("backup_ok", "Last backup succeeded", ["device"], registry=REGISTRY)
BACKUP_TIME = Gauge("backup_last_success_timestamp_seconds", "Last good backup",
                    ["device"], registry=REGISTRY)
_macs = {}  # switch -> label tuples currently exported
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


def update_macs(switch, rows):
    for labels in _macs.pop(switch, []):
        MAC.remove(*labels)
    _macs[switch] = {(switch, str(v), m, p, ip, link) for v, m, p, ip, link in rows}
    for labels in _macs[switch]:
        MAC.labels(*labels).set(1)


async def collect_macs(switches, gateway, creds):
    """Return {switch name: (joined rows, errors)}."""
    arp = {}
    if gateway:
        try:
            arp = await arp_table(gateway["host"], creds, gateway.get("port", 161))
        except Exception as exc:
            logging.warning("gateway ARP failed: %s", exc)

    async def one(sw):
        try:
            rows, errors = await mac_table(sw["host"], creds, sw.get("port", 161))
        except Exception as exc:
            rows, errors = [], [str(exc)]
        return sw["name"], (join_ips(rows, arp), errors)

    return dict(await asyncio.gather(*(one(s) for s in switches)))


async def mac_loop(switches, gateway, creds):
    while True:
        for name, (rows, errors) in (await collect_macs(switches, gateway, creds)).items():
            update_macs(name, rows)
            for error in errors:
                logging.warning("%s MAC table: %s", name, error)
        await asyncio.sleep(int(os.getenv("MAC_SECONDS", "300")))


def update_gateway(data, wan):
    """data=None means the poll failed. Unknown values are not exported."""
    for gauge in (*FG_PORT.values(), FG_WAN):
        gauge.clear()
    FG_UP.set(1 if data else 0)
    for key, gauge in FG.items():
        gauge.clear()
        if data and data.get(key) is not None:
            gauge.labels("fortigate").set(data[key])
    for p in (data or {}).get("ports", []):
        for key, gauge in FG_PORT.items():
            gauge.labels(p["name"]).set(int(p["oper_up" if key == "up" else key]))
        if p["name"] in wan:
            FG_WAN.labels(p["name"]).set(int(p["oper_up"]))


def update_sdwan(links):
    for gauge in SDWAN.values():
        gauge.clear()
    for link in links:
        for key, gauge in SDWAN.items():
            gauge.labels(link["port"], link["check"]).set(float(link[key]))


def update_backups(path):
    BACKUP_OK.clear()
    BACKUP_TIME.clear()
    try:
        with open(path) as f:
            data = json.load(f)
    except FileNotFoundError:
        return
    except (OSError, ValueError) as exc:
        logging.warning("backup status unreadable: %s", exc)
        return
    for device, state in data.items():
        BACKUP_OK.labels(device).set(int(state["ok"]))
        BACKUP_TIME.labels(device).set(state["last_success"])


async def poll_gateway(gateway, creds):
    try:
        data = await poll(gateway["host"], creds, gateway.get("port", 161), FORTIGATE_OIDS)
    except Exception as exc:
        logging.warning("FortiGate failed: %s", exc)
        data = None
    update_gateway(data, gateway.get("wan", []))
    links = []
    if data:
        try:
            links = await sdwan_health(gateway["host"], creds, gateway.get("port", 161))
        except Exception as exc:
            logging.warning("SD-WAN health failed: %s", exc)
        data["sdwan"] = links
    update_sdwan(links)
    return data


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
        config = yaml.safe_load(f)
    switches, gateway = config["switches"], config.get("gateway")
    if not once:
        start_http_server(9105, registry=REGISTRY)
        background = asyncio.create_task(mac_loop(switches, gateway, creds))  # keep a reference
    while True:
        update_backups(os.getenv("BACKUP_STATUS", "status/backup.json"))
        jobs = [poll_one(s, creds) for s in switches]
        if gateway:
            jobs.append(poll_gateway(gateway, creds))
        results = await asyncio.gather(*jobs)
        if gateway:
            fg = results.pop()
        if once:
            if gateway:
                print(f"\nFortiGate: {'UP' if fg else 'DOWN'}")
                if fg:
                    print(f"  CPU: {fg['cpu']}%  Memory: {fg['memory']}%  Sessions: {fg['sessions']}")
                    for link in fg["sdwan"]:
                        print(f"  {link['port']:<8}{'alive' if link['up'] else 'DEAD':<7}"
                              f"latency {link['latency_ms']} ms  loss {link['loss_percent']}%")
                    for p in fg["ports"]:
                        print(f"  {p['name']:<24}{'up' if p['oper_up'] else 'down'}")
            for name, data in results:
                print(f"\n{name}: {'UP' if data else 'DOWN'}")
                if data:
                    print(f"  CPU: {data['cpu']}%  Memory: {data['memory']}%")
                for p in (data or {}).get("ports", []):
                    state = "up" if p["oper_up"] else ("down" if p["admin_up"] else "disabled")
                    print(f"  {p['name']:<24}{state:<10}{p['speed_mbps']} Mbps")
            if macs:
                for name, (rows, errors) in (await collect_macs(switches, gateway, creds)).items():
                    print(f"\n{name} MAC table ({len(rows)} entries)")
                    for vlan, mac, port, ip, link in rows:
                        print(f"  {vlan:<6}{mac:<20}{port:<16}{ip:<16}{link}")
                    for error in errors:
                        print(f"  ! {error}")
            return
        await asyncio.sleep(int(os.getenv("POLL_SECONDS", "60")))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run("--once" in sys.argv or "--macs" in sys.argv, "--macs" in sys.argv))
