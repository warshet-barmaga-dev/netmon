"""SNMPv3 (SHA + AES128) reader for standard MIBs."""
from dataclasses import dataclass

from pysnmp.hlapi.v3arch.asyncio import (
    ContextData, ObjectIdentity, ObjectType, SnmpEngine, UdpTransportTarget,
    UsmUserData, bulk_walk_cmd, get_cmd,
    usmAesCfb128Protocol, usmHMACSHAAuthProtocol,
)

from collector import cisco, fortigate

UPTIME = "1.3.6.1.2.1.1.3.0"
IF = "1.3.6.1.2.1.2.2.1."      # IF-MIB ifTable
IFX = "1.3.6.1.2.1.31.1.1.1."  # IF-MIB ifXTable (64-bit counters)
COLUMNS = {
    "name": IFX + "1", "admin": IF + "7", "oper": IF + "8",
    "in_octets": IFX + "6", "out_octets": IFX + "10",
    "speed_mbps": IFX + "15", "in_errors": IF + "14", "out_errors": IF + "20",
}


@dataclass
class Creds:
    user: str
    auth: str
    priv: str


async def _session(host, creds, port):
    engine = SnmpEngine()
    user = UsmUserData(creds.user, creds.auth, creds.priv,
                       authProtocol=usmHMACSHAAuthProtocol,
                       privProtocol=usmAesCfb128Protocol)
    target = await UdpTransportTarget.create((host, port), timeout=3, retries=1)
    return engine, user, target


async def _walk(session, oid, context=""):
    """Return {index suffix: value} under oid."""
    rows = {}
    async for err, status, _, binds in bulk_walk_cmd(
            *session, ContextData(contextName=context), 0, 25,
            ObjectType(ObjectIdentity(oid)),
            lexicographicMode=False, lookupMib=False):
        if err or status:
            raise RuntimeError(str(err or status.prettyPrint()))
        for name, value in binds:
            rows[str(name)[len(oid) + 1:]] = value
    return rows


async def poll(host, creds, port=161, extra=None):
    """Return uptime, ports, cpu and memory; raise RuntimeError on failure."""
    session = await _session(host, creds, port)
    try:
        err, status, _, binds = await get_cmd(
            *session, ContextData(), ObjectType(ObjectIdentity(UPTIME)), lookupMib=False)
        if err or status:
            raise RuntimeError(f"{host}: {err or status.prettyPrint()}")
        uptime = int(binds[0][1]) / 100

        table = {}
        for field, oid in COLUMNS.items():
            for index, value in (await _walk(session, oid)).items():
                table.setdefault(int(index), {})[field] = value
        cpu = cisco.cpu_percent(await _walk(session, cisco.CPU_5MIN))
        memory = cisco.memory_percent(await _walk(session, cisco.MEM_USED),
                                      await _walk(session, cisco.MEM_FREE))
        extras = {}
        for key, oid in (extra or {}).items():
            value = (await _walk(session, oid)).get("0")
            extras[key] = None if value is None else int(value)
    finally:
        session[0].close_dispatcher()

    ports = []
    for _, row in sorted(table.items()):
        if "name" not in row or "oper" not in row:
            continue
        ports.append({
            "name": str(row["name"]),
            "admin_up": int(row.get("admin", 2)) == 1,
            "oper_up": int(row["oper"]) == 1,
            **{k: int(row.get(k, 0)) for k in
               ("in_octets", "out_octets", "speed_mbps", "in_errors", "out_errors")},
        })
    return {"uptime": uptime, "ports": ports, "cpu": cpu, "memory": memory, **extras}


async def mac_table(host, creds, port=161):
    """Return (rows of (vlan, mac, port), list of per-VLAN error messages)."""
    session = await _session(host, creds, port)
    rows, errors = [], []
    try:
        names = await _walk(session, COLUMNS["name"])
        for vlan in cisco.active_vlans(await _walk(session, cisco.VLAN_STATE)):
            try:
                context = f"vlan-{vlan}"
                fdb = await _walk(session, cisco.FDB_PORT, context)
                bridge = await _walk(session, cisco.BRIDGE_IFINDEX, context)
                rows += cisco.mac_rows(vlan, fdb, bridge, names)
            except RuntimeError as exc:
                errors.append(f"VLAN {vlan}: {exc}")
    finally:
        session[0].close_dispatcher()
    return rows, errors


async def arp_table(host, creds, port=161):
    """Return {mac: ip} from a gateway (FortiGate)."""
    session = await _session(host, creds, port)
    try:
        return cisco.arp_entries(await _walk(session, "1.3.6.1.2.1.4.22.1.2"))
    finally:
        session[0].close_dispatcher()


async def sdwan_health(host, creds, port=161):
    session = await _session(host, creds, port)
    try:
        return fortigate.health_links(await _walk(session, fortigate.HEALTH_TABLE))
    finally:
        session[0].close_dispatcher()
