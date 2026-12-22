# netmon (phase 1: one test switch)

## Run
1. Copy `.env.example` to `.env` and `switches.example.yml` to `switches.yml`, then edit both.
2. On the switch, create a read-only SNMPv3 user (SHA + AES128) and allow this PC's IP.
3. Check the ports: `docker compose run --rm collector python -m collector.main --once`
MAC table: add `--macs` instead of `--once` (rebuild first: `docker compose build`). Switch setup: `docs/cisco-c9200-snmp.md`.
4. Start everything: `docker compose up -d --build`

Grafana: http://localhost:3000 (user `admin`). Prometheus: http://localhost:9090

## Tests (Linux only)
Needs a local snmpd on 127.0.0.1:1161 with SNMPv3 user `monitor`
(auth `authpass123`, priv `privpass123`, SHA + AES). Then: `pip install -r requirements.txt pytest && python -m pytest`

## Not included yet
IP addresses for MACs, FortiGate, APs, Wazuh, traffic logs.
Alerts show in Prometheus only; sending them (Alertmanager) comes next.
