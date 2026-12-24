from collector.cisco import arp_entries, join_ips
from collector.main import update_macs, REGISTRY

def test_arp_entries_reads_ip_from_index_and_skips_empty_mac():
    rows = {"10.172.16.20.20": bytes.fromhex("0050569ddef3"), "10.172.16.20.1": bytes(6)}
    assert arp_entries(rows) == {"00:50:56:9d:de:f3": "172.16.20.20"}

def test_join_adds_ip_and_marks_uplinks():
    rows = [(20, "aa", "Gi1/0/1")] + [(20, f"m{i}", "Te1/1/1") for i in range(6)]
    out = join_ips(rows, {"aa": "10.0.0.1"}, uplink_macs=5)
    assert (20, "aa", "Gi1/0/1", "10.0.0.1", "access") in out
    assert all(r[4] == "uplink" and r[3] == "" for r in out if r[2] == "Te1/1/1")

def test_update_macs_replaces_old_rows():
    labels = dict(switch="s", vlan="20", mac="aa", port="Gi1/0/1", ip="10.0.0.1", link="access")
    update_macs("s", [(20, "aa", "Gi1/0/1", "10.0.0.1", "access")])
    assert REGISTRY.get_sample_value("switch_mac_info", labels) == 1
    update_macs("s", [])
    assert REGISTRY.get_sample_value("switch_mac_info", labels) is None
