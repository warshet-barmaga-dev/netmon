"""Apply the commands in a file to the switches listed in switches.yml.

Usage: push_config.py commands.txt [switch-name ...]
<NAME> in a command is asked for at run time and never stored.
"""
import getpass
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER = r"<([A-Z_-]+)>"


def load_commands(text, ask):
    lines = [l.rstrip() for l in text.splitlines() if l.strip() and not l.startswith("#")]
    skip = {"configure terminal", "conf t", "end", "write memory", "wr"}  # done by the script
    lines = [l for l in lines if l.strip().lower() not in skip]
    values = {n: ask(n) for n in dict.fromkeys(re.findall(PLACEHOLDER, "\n".join(lines)))}
    return [re.sub(PLACEHOLDER, lambda m: values[m[1]], l) for l in lines], list(values.values())


def apply(conn, commands, secrets):
    """Send the commands; save only if the switch reported no error."""
    output = conn.send_config_set(commands, error_pattern=r"% (Invalid|Incomplete|Ambiguous)")
    conn.save_config()
    for secret in filter(None, secrets):
        output = output.replace(secret, "****")
    return output


def connect(host, user, password):
    from netmiko import ConnectHandler
    return ConnectHandler(device_type="cisco_ios", host=host, username=user,
                          password=password, secret=password, conn_timeout=20)


def main(args, ask=getpass.getpass, open_conn=connect):
    if not args:
        sys.exit(__doc__)
    switches = yaml.safe_load((ROOT / "switches.yml").read_text())["switches"]
    only = set(args[1:])
    targets = [s for s in switches if not only or s["name"] in only]
    unknown = only - {s["name"] for s in switches}
    if unknown or not targets:
        sys.exit(f"unknown switch name: {', '.join(unknown) or 'none selected'}")
    commands, secrets = load_commands(Path(args[0]).read_text(), lambda n: ask(f"{n}: "))
    user = input("Admin username: ")
    password = ask("Admin password: ")
    shown = load_commands(Path(args[0]).read_text(), lambda n: f"<{n}>")[0]
    print("\nCommands:", *shown, sep="\n  ")
    print("\nSwitches:", ", ".join(s["name"] for s in targets))
    if input("Type yes to apply: ").strip() != "yes":
        sys.exit("cancelled")
    failed = []
    for sw in targets:
        try:
            with open_conn(sw["host"], user, password) as conn:
                if not conn.check_enable_mode():
                    conn.enable()
                apply(conn, commands, secrets)
            print(f"{sw['name']}: OK")
        except Exception as exc:
            message = str(exc)
            for secret in filter(None, [password, *secrets]):
                message = message.replace(secret, "****")
            failed.append(sw["name"])
            print(f"{sw['name']}: FAILED ({message.strip()[:200]})")
    print("\nFailed:", ", ".join(failed) or "none")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
