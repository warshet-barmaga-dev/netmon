from collector.main import update_gateway, REGISTRY

DATA = {"uptime": 10, "cpu": 12, "memory": 40, "sessions": 900,
        "ports": [{"name": "wan1", "oper_up": True, "admin_up": True, "in_octets": 5,
                   "out_octets": 6, "in_errors": 0, "out_errors": 0, "speed_mbps": 1000},
                  {"name": "wan2", "oper_up": False, "admin_up": True, "in_octets": 0,
                   "out_octets": 0, "in_errors": 0, "out_errors": 0, "speed_mbps": 0}]}
get = REGISTRY.get_sample_value

def test_gateway_metrics_and_wan_state():
    update_gateway(DATA, ["wan1", "wan2", "typo"])
    assert get("fortigate_up") == 1 and get("fortigate_cpu_percent", {"device": "fortigate"}) == 12
    assert get("fortigate_sessions", {"device": "fortigate"}) == 900
    assert get("fortigate_wan_up", {"port": "wan1"}) == 1
    assert get("fortigate_wan_up", {"port": "wan2"}) == 0
    assert get("fortigate_wan_up", {"port": "typo"}) is None

def test_gateway_down_drops_stale_values():
    update_gateway(DATA, ["wan1"])
    update_gateway(None, ["wan1"])
    assert get("fortigate_up") == 0
    assert get("fortigate_wan_up", {"port": "wan1"}) is None
    assert get("fortigate_port_up", {"port": "wan1"}) is None
    assert get("fortigate_sessions", {"device": "fortigate"}) is None
