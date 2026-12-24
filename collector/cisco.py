"""Cisco IOS XE (Catalyst 9200 / 9200L) specifics."""
CPU_5MIN = "1.3.6.1.4.1.9.9.109.1.1.1.1.8"      # cpmCPUTotal5minRev
MEM_USED = "1.3.6.1.4.1.9.9.109.1.1.1.1.12"     # cpmCPUMemoryUsed
MEM_FREE = "1.3.6.1.4.1.9.9.109.1.1.1.1.13"     # cpmCPUMemoryFree
VLAN_STATE = "1.3.6.1.4.1.9.9.46.1.3.1.1.2"     # vtpVlanState
FDB_PORT = "1.3.6.1.2.1.17.4.3.1.2"             # dot1dTpFdbPort (per VLAN)
BRIDGE_IFINDEX = "1.3.6.1.2.1.17.1.4.1.2"       # dot1dBasePortIfIndex (per VLAN)


def cpu_percent(cpu):
    return max((int(v) for v in cpu.values()), default=None)


def memory_percent(used, free):
    values = [100 * int(used[k]) / (int(used[k]) + int(free[k]))
              for k in used if k in free and int(used[k]) + int(free[k])]
    return round(max(values), 1) if values else None


def active_vlans(state):
    vlans = (int(k.rsplit(".", 1)[-1]) for k, v in state.items() if int(v) == 1)
    return sorted(v for v in vlans if not 1002 <= v <= 1005)


def mac_rows(vlan, fdb, bridge_ifindex, names):
    rows = []
    for suffix, port in fdb.items():
        ifindex = bridge_ifindex.get(str(int(port)))
        if ifindex is None:
            continue
        mac = ":".join(f"{int(o):02x}" for o in suffix.split("."))
        rows.append((vlan, mac, str(names.get(str(int(ifindex)), int(ifindex)))))
    return sorted(rows)


def arp_entries(rows):
    """ipNetToMediaPhysAddress rows (index ifIndex.a.b.c.d) -> {mac: ip}."""
    result = {}
    for suffix, value in rows.items():
        raw = bytes(value)
        if len(raw) == 6 and any(raw):
            result[":".join(f"{b:02x}" for b in raw)] = ".".join(suffix.split(".")[-4:])
    return result


def join_ips(rows, arp, uplink_macs=5):
    """(vlan, mac, port) -> (vlan, mac, port, ip, "access" | "uplink")."""
    macs = {}
    for _, mac, port in rows:
        macs.setdefault(port, set()).add(mac)
    return [(vlan, mac, port, arp.get(mac, ""),
             "uplink" if len(macs[port]) > uplink_macs else "access")
            for vlan, mac, port in rows]
