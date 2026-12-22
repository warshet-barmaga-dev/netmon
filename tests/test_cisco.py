"""Pure parsing tests, no switch needed."""
from collector.cisco import cpu_percent, memory_percent, active_vlans, mac_rows

def test_cpu_takes_busiest_and_handles_missing():
    assert cpu_percent({"1": 7, "2": 31}) == 31
    assert cpu_percent({}) is None

def test_memory_percent():
    assert memory_percent({"1": 750}, {"1": 250}) == 75.0
    assert memory_percent({}, {}) is None

def test_active_vlans_skips_reserved_and_inactive():
    assert active_vlans({"1.1": 1, "1.10": 1, "1.20": 2, "1.1002": 1}) == [1, 10]

def test_mac_rows_maps_bridge_port_to_name():
    rows = mac_rows(10, fdb={"0.17.34.170.187.204": 5, "0.1.2.3.4.5": 0},
                    bridge_ifindex={"5": 10105}, names={"10105": "Gi1/0/5"})
    assert rows == [(10, "00:11:22:aa:bb:cc", "Gi1/0/5")]
