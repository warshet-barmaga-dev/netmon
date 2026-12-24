from collector.fortigate import health_links
from collector.main import update_sdwan, REGISTRY

ROWS = {"2.1": b"Ping 8.8.8.8", "4.1": 0, "5.1": b"41.984", "6.1": b"4.573", "9.1": b"1.000", "14.1": b"port3",
        "2.2": b"Ping 8.8.8.8", "4.2": 1, "5.2": b"0.000", "6.2": b"0.000", "9.2": b"100.000", "14.2": b"port1"}
get = REGISTRY.get_sample_value

def test_parse_and_export_then_clear():
    links = health_links(ROWS)
    assert links[0] == {"check": "Ping 8.8.8.8", "port": "port3", "up": True,
                        "latency_ms": 41.984, "jitter_ms": 4.573, "loss_percent": 1.0}
    assert links[1]["up"] is False
    update_sdwan(links)
    labels = {"check": "Ping 8.8.8.8", "port": "port1"}
    assert get("fortigate_sdwan_up", labels) == 0
    assert get("fortigate_sdwan_loss_percent", labels) == 100
    update_sdwan([])
    assert get("fortigate_sdwan_up", labels) is None
