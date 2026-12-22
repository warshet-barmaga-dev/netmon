# SNMPv3 on Catalyst 9200 / 9200L (read-only)

Replace the IP and both passwords (8+ characters). Try on one switch first.

```
configure terminal
 ip access-list standard SNMP-NETMON
  permit host <MONITOR-PC-IP>
 snmp-server view NETMON iso included
 snmp-server group NETMON-RO v3 priv read NETMON access SNMP-NETMON
 snmp-server group NETMON-RO v3 priv context vlan- match prefix read NETMON access SNMP-NETMON
 snmp-server user monitor NETMON-RO v3 auth sha <AUTH-PASS> priv aes 128 <PRIV-PASS>
end
show snmp group
show snmp user
write memory
```

The `context vlan-` line is needed to read the MAC table.
