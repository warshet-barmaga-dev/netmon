"""Back up switch and FortiGate configs into a local git repo.

The backups hold password hashes: never push them to GitHub.
Usage: python backup/backup.py [device-name ...]
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VOLATILE = {  # lines that differ between reads without a real change
    "cisco": r"(?m)^(! Last configuration change.*|! NVRAM config last updated.*|"
             r"! No configuration change.*|Current configuration.*|ntp clock-period.*)\n",
    "fortigate": r"(?m)^(#conf_file_ver.*|\s*set \S+ ENC .*)\n",
}


def check(text, kind):
    """Refuse to store error messages or cut-off output."""
    complete = (re.search(r"(?m)^end\s*$", text) if kind == "cisco"
                else "config system global" in text)
    if not complete or "--More--" in text:
        raise RuntimeError("incomplete config: " + text.strip()[:120])


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=netmon",
                           "-c", "user.email=netmon@localhost", *args],
                          check=True, capture_output=True, text=True).stdout


def save(repo, name, text, kind):
    """Store the full config. Return "new", "changed" or "same"."""
    repo = Path(repo)
    repo.mkdir(mode=0o700, parents=True, exist_ok=True)
    repo.chmod(0o700)
    if not (repo / ".git").exists():
        _git(repo, "init", "-q")
    path = repo / f"{name}.cfg"
    text = text.replace("\r\n", "\n")
    strip = lambda s: re.sub(VOLATILE[kind], "", s)
    if path.exists() and strip(path.read_text()) == strip(text):
        return "same"
    status = "changed" if path.exists() else "new"
    path.write_text(text)
    _git(repo, "add", path.name)
    _git(repo, "commit", "-q", "-m", f"{name}: {status}")
    return status


def record(path, name, ok, now=None):
    """Keep each device's last result for the dashboard (no config data)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(path.read_text()) if path.exists() else {}
    now = int(now or time.time())
    old = data.get(name, {})
    data[name] = {"ok": ok, "last_success": now if ok else old.get("last_success", 0),
                  "last_run": now}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    tmp.replace(path)


def fetch(host, kind, user, password):
    if kind == "cisco":
        from netmiko import ConnectHandler
        with ConnectHandler(device_type="cisco_ios", host=host, username=user,
                            password=password, conn_timeout=20) as conn:
            return conn.send_command("show running-config", read_timeout=120)
    import paramiko  # FortiGate: a single SSH command needs no write access
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        client.connect(host, username=user, password=password, timeout=20,
                       look_for_keys=False, allow_agent=False)
        return client.exec_command("show", timeout=120)[1].read().decode(errors="replace")
    finally:
        client.close()


def main(only):
    import yaml
    env = dict(line.split("=", 1) for line in
               (ROOT / "backup.env").read_text().splitlines()
               if "=" in line and not line.startswith("#"))
    config = yaml.safe_load((ROOT / "switches.yml").read_text())
    devices = [(s["name"], s["host"], "cisco") for s in config["switches"]]
    if config.get("gateway"):
        devices.append(("fortigate", config["gateway"]["host"], "fortigate"))
    repo = Path(os.getenv("BACKUP_DIR", Path.home() / "netmon-backups"))
    failed = 0
    for name, host, kind in devices:
        if only and name not in only:
            continue
        prefix = "FGT" if kind == "fortigate" else "SW"
        try:
            text = fetch(host, kind, env[f"{prefix}_USER"], env[f"{prefix}_PASS"])
            check(text, kind)
            print(f"{name}: {save(repo, name, text, kind)}")
            record(ROOT / "status" / "backup.json", name, True)
        except Exception as exc:
            failed += 1
            print(f"{name}: FAILED ({exc})")
            record(ROOT / "status" / "backup.json", name, False)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
