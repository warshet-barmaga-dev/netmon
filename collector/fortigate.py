"""FortiGate SD-WAN health check table (fgVWLHealthCheckLinkTable)."""
HEALTH_TABLE = "1.3.6.1.4.1.12356.101.4.9.2.1"


def _text(value):
    return bytes(value).decode(errors="replace")


def health_links(rows):
    """rows: {"column.index": value}. Column 4 is state (0 alive, 1 dead)."""
    table = {}
    for suffix, value in rows.items():
        column, index = suffix.split(".")
        table.setdefault(int(index), {})[int(column)] = value
    return [{"check": _text(r[2]), "port": _text(r[14]), "up": int(r[4]) == 0,
             "latency_ms": float(_text(r[5])), "jitter_ms": float(_text(r[6])),
             "loss_percent": float(_text(r[9]))}
            for _, r in sorted(table.items()) if {2, 4, 5, 6, 9, 14} <= r.keys()]
