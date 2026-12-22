# Network Monitoring Platform: Design

Status: approved direction, details open (see section 10)

## 1. Goal
One server to monitor the network and servers, collect security events and report employee web usage.

Environment: 30 servers, 20 switches, 1 FortiGate, 40 Aruba APs, Active Directory.

Non-goals (v1): changing device configuration, SSL deep inspection, high availability.

## 2. Approaches considered
| Approach | Trade-off |
|---|---|
| Build everything | Most learning, very slow |
| Collector + Prometheus + Grafana | Fast, no custom UI |
| **Chosen: the above + small web app** | More work, gives inventory and port/MAC/IP views |

Language: Python.

## 3. Components
| Component | Job |
|---|---|
| Collector (Python) | SNMP and FortiGate REST polling, exposes metrics |
| Prometheus + Alertmanager | Metrics storage and alerts |
| Grafana | Graphs and reports |
| PostgreSQL | Inventory, port/MAC/IP history |
| FastAPI + React | Inventory and port views |
| Vector + ClickHouse | FortiGate traffic logs (syslog) |
| Wazuh | Server agents, device security syslog, DC events |

## 4. Data sources
- Switches: SNMPv3 (IF-MIB, BRIDGE/Q-BRIDGE-MIB, LLDP-MIB). CPU/RAM OIDs are vendor specific.
- IP to MAC: ARP table of the L3 gateway. Names: DHCP leases.
- FortiGate: REST API (read-only admin, trusted host), SNMPv3, syslog.
- APs: Aruba Instant virtual controller via SNMP (to verify per cluster).
- Servers: node_exporter / windows_exporter, Wazuh agent.
- Users: FSSO from AD, service accounts excluded.

## 5. Polling and retention (proposed)
- Status and interface counters: 60 s. MAC/ARP tables: 5 min.
- Metrics: 90 days. Traffic logs: 90 days. Confirm with management.

## 6. Initial alerts (proposed)
- Device unreachable for 3 min
- Uplink down, or over 80% for 10 min
- CPU or RAM over 90% for 10 min
- Disk over 85%
- New unknown MAC
- Repeated failed logins / account lockout

## 7. Security and privacy
- Read-only accounts only. Secrets in `.env`, never in Git.
- Web UI behind login and HTTPS, reachable from the management VLAN only.
- Traffic reports restricted to named people; written employee notice, reviewed by HR/legal.

## 8. Server sizing (estimate)
Ubuntu LTS, 8 vCPU, 16 GB RAM minimum. Disk: measure one week of logs before sizing; plan for 500 GB or more. Split Wazuh to its own VM if RAM or disk gets tight.

## 9. Phases (each ends with a working check)
1. Repo, Docker Compose, poll **one** test switch. Check: port status matches the switch WebUI.
2. All switches + FortiGate, Prometheus, Grafana, alerts. Check: unplugging a test port shows up.
3. Inventory API and UI with port > MAC > IP > name. Check: 5 devices verified by hand.
4. Move to Ubuntu. Check: same results as on Windows.
5. Wazuh and agents. Check: a failed login appears.
6. FSSO, traffic logs, usage reports. Check: a test user's download shows the right size.

### Windows to Ubuntu
- Run everything in Docker Compose; no hardcoded Windows paths.
- Force LF line endings with `.gitattributes`.
- Allow the Windows host IP in device SNMP ACLs, then replace it with the Ubuntu IP.
- Leave Wazuh and syslog ingestion for Ubuntu.

## 10. Open items
- Switch vendors and models
- Number of Aruba Instant clusters
- Which device is the L3 gateway and DHCP server
- Log retention period and who can view reports
- FortiGuard web filter license status
