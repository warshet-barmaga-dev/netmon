"""Needs a test SNMPv3 agent on 127.0.0.1:1161 (see README)."""
import asyncio
from collector.snmp import poll, Creds
from collector.main import update, REGISTRY

CREDS = Creds("monitor", "authpass123", "privpass123")

def test_poll_reads_ports():
    d = asyncio.run(poll("127.0.0.1", CREDS, port=1161))
    lo = next(p for p in d["ports"] if p["name"] == "lo")
    assert lo["oper_up"] and lo["admin_up"] and d["uptime"] >= 0

def test_update_exports_metrics_and_marks_down():
    d = asyncio.run(poll("127.0.0.1", CREDS, port=1161))
    update("sw1", d)
    assert REGISTRY.get_sample_value("switch_up", {"switch": "sw1"}) == 1
    assert REGISTRY.get_sample_value("switch_port_up", {"switch": "sw1", "port": "lo"}) == 1
    update("sw1", None)
    assert REGISTRY.get_sample_value("switch_up", {"switch": "sw1"}) == 0
    assert REGISTRY.get_sample_value("switch_port_up", {"switch": "sw1", "port": "lo"}) is None

def test_wrong_password_fails():
    bad = Creds("monitor", "wrongpass123", "privpass123")
    try:
        asyncio.run(poll("127.0.0.1", bad, port=1161))
    except RuntimeError:
        return
    raise AssertionError("expected RuntimeError")
