# Lab Results

All measurements below were collected on Cisco IOL (`IOS XE 26.02.1`) in Containerlab `0.83` running named-mode EIGRP AS 100.

- Route advertisement raw data (7 scenarios): [raw/20261130-153244/results.json](raw/20261130-153244/results.json)
- Query counter & debug raw data (3 scenarios × 2 triggers): [raw/query-20261201-094825/results.json](raw/query-20261201-094825/results.json)

## 1. Route advertisement from the branch (HUB1 view, 7/7 matched expectations)

| Scenario | SPOKE config | Connected `10.3.10.0/24` | Summary `10.3.20.0/23` | Static `172.16.3.0/24` | SITE-R2 `10.4.0.0/24` | Transit via SPOKE when HUB1–HUB2 down | HUB1 neighbor detail | Suppressing queries |
|---|---|---|---|---|---|---|---|---|
| S0 | `(no stub)` | yes | yes | yes | yes | yes (branch becomes transit) | Normal peer | no |
| S1 | `eigrp stub` | yes | yes | no | no | no | `CONNECTED SUMMARY` | yes |
| S2 | `eigrp stub connected` | yes | no | no | no | no | `CONNECTED` | yes |
| S3 | `eigrp stub connected static` | yes | no | yes | no | no | `CONNECTED STATIC` | yes |
| S4 | `eigrp stub receive-only` | no | no | no | no | no | `RECEIVE-ONLY` | yes |
| S5 | `eigrp stub connected summary leak-map LEAK` | yes | yes | no | no | yes (leaked `10.2.0.0/24` on purpose) | `CONNECTED SUMMARY LEAKMAP` | yes |
| S6 | `eigrp stub-site 100:1` + `stub-site wan-interface` | yes | yes | yes | yes | no | `CONNECTED STATIC SUMMARY REDISTRIBUTED` | yes |

Classic `eigrp stub` (`S1`) hides routers inside the branch (`10.4.0.0/24` is missing from `HUB1`), whereas `eigrp stub-site` (`S6`) advertises `10.4.0.0/24` while blocking transit and suppressing hub queries.

## 2. Inside the branch (SITE-R2 view)

| Scenario | EIGRP routes on SITE-R2 | Learns hub LANs (`10.1.0.0/24`, `10.2.0.0/24`)? | How SITE-R2 sees SPOKE |
|---|---|---|---|
| S0 (no stub) | 12 | yes | Normal neighbor |
| S1 (`eigrp stub`) | 6 (only SPOKE's own connected routes) | no | `Stub Peer Advertising (CONNECTED SUMMARY ) Routes`, `Suppressing queries` |
| S6 (`eigrp stub-site 100:1`) | 12 | yes | Normal neighbor |

Classic `eigrp stub` applies router-wide and blocks hub routes toward `SITE-R2` as well. With `eigrp stub-site`, `Ethernet0/3` toward `SITE-R2` stays regular EIGRP.

## 3. Query counts (`show ip eigrp traffic` deltas)

Packet deltas measured before and 15 seconds after each interface shutdown, paired with `debug eigrp packets query reply`.

### Trigger A: hub-side failure (shut HUB1 `Ethernet0/2`, the HUB1–HUB2 link)

| Scenario | HUB1 sends Query | HUB2 sends Query | SPOKE receives Query | SPOKE sends Reply | SITE-R2 receives Query |
|---|---|---|---|---|---|
| S0 (no stub) | 1 | 1 | 2 | 2 | 0 |
| S1 (`eigrp stub`) | 0 | 0 | 0 | 0 | 0 |
| S6 (`eigrp stub-site`) | 0 | 0 | 0 | 0 | 0 |

### Trigger B: branch-side failure (shut SITE-R2 `Loopback100`, `10.4.0.0/24`)

| Scenario | SITE-R2 sends Query | SPOKE recv / send | HUB1 recv / send | HUB2 recv / send |
|---|---|---|---|---|
| S0 (no stub) | 1 | 1 / 2 | 2 / 1 | 2 / 1 |
| S1 (`eigrp stub`) | 0 | 0 / 2 | 1 / 0 | 1 / 0 |
| S6 (`eigrp stub-site`) | 1 | 1 / 2 | 2 / 1 | 2 / 1 |

Stub and `stub-site` stop upstream neighbors from querying the stub router, not the stub router from querying upstream when a branch route disappears.

## 4. Key debug excerpts (verbatim)

### S0 Trigger A — HUB1 sends Query and gets Reply in 13 ms ([S0_A_HUB1_debug.txt](raw/query-20261201-094825/S0_A_HUB1_debug.txt))

```text
*Dec  1 2026 01:49:08.225: %DUAL-5-NBRCHANGE: EIGRP-IPv4 100: Neighbor 192.168.12.2 (Ethernet0/2) is down: interface down
*Dec  1 01:49:08.235: EIGRP: Enqueueing QUERY on Et0/1 - paklen 0 tid 0 iidbQ un/rely 0/1 serno 162-164
*Dec  1 01:49:08.236: EIGRP: Sending QUERY on Et0/1 - paklen 134 tid 0
*Dec  1 01:49:08.236:   AS 100, Flags 0x0:(NULL), Seq 52/0 interfaceQ 0/0 iidbQ un/rely 0/0 serno 162-164
*Dec  1 2026 01:49:08.242: %SYS-5-CONFIG_I: Configured from console by admin on vty3 (172.20.20.1)
*Dec  1 01:49:08.249: EIGRP: Received REPLY on Et0/1 - paklen 134 nbr 192.168.13.2
*Dec  1 01:49:08.249:   AS 100, Flags 0x0:(NULL), Seq 84/53 interfaceQ 0/0 iidbQ un/rely 0/0 peerQ un/rely 0/0
```

### S0 Trigger A — SPOKE answers both HUB1 and HUB2 (~12 s later) without querying SITE-R2 ([S0_A_SPOKE_debug.txt](raw/query-20261201-094825/S0_A_SPOKE_debug.txt))

```text
*Dec  1 01:49:08.236: EIGRP: Received QUERY on Et0/1 - paklen 134 nbr 192.168.13.1
*Dec  1 01:49:08.236:   AS 100, Flags 0x0:(NULL), Seq 52/0 interfaceQ 0/0 iidbQ un/rely 0/0 peerQ un/rely 0/0
*Dec  1 01:49:08.238:  Ignored Route 192.168.23.0/30, Duplicate Router ID: 3.3.3.3, from Neighbor 192.168.13.1--Poison 
*Dec  1 01:49:08.246: EIGRP: Enqueueing REPLY on Et0/1 - paklen 0 nbr 192.168.13.1 tid 0 iidbQ un/rely 0/1 peerQ un/rely 0/0 serno 95-97
*Dec  1 01:49:08.249: EIGRP: Sending REPLY on Et0/1 - paklen 134 nbr 192.168.13.1 tid 0
*Dec  1 01:49:08.249:   AS 100, Flags 0x0:(NULL), Seq 84/53 interfaceQ 0/0 iidbQ un/rely 0/0 peerQ un/rely 0/1 serno 95-97
*Dec  1 01:49:20.399: EIGRP: Received QUERY on Et0/2 - paklen 89 nbr 192.168.23.1
*Dec  1 01:49:20.399:   AS 100, Flags 0x0:(NULL), Seq 53/0 interfaceQ 0/0 iidbQ un/rely 0/0 peerQ un/rely 0/0
*Dec  1 01:49:20.405:  Ignored Route 192.168.13.0/30, Duplicate Router ID: 3.3.3.3, from Neighbor 192.168.23.1--Poison 
*Dec  1 01:49:20.410: EIGRP: Enqueueing REPLY on Et0/2 - paklen 0 nbr 192.168.23.1 tid 0 iidbQ un/rely 0/1 peerQ un/rely 0/0 serno 99-100
*Dec  1 01:49:20.413: EIGRP: Sending REPLY on Et0/2 - paklen 89 nbr 192.168.23.1 tid 0
*Dec  1 01:49:20.413:   AS 100, Flags 0x0:(NULL), Seq 88/54 interfaceQ 0/0 iidbQ un/rely 0/0 peerQ un/rely 0/1 serno 99-100
```

### S6 Trigger A — HUB1 log buffer under `eigrp stub-site`: zero Queries or Replies ([S6_A_HUB1_debug.txt](raw/query-20261201-094825/S6_A_HUB1_debug.txt))

```text
*Dec  1 2026 01:53:34.318: %SYS-4-LOG_CLEARED: Logging buffer was cleared by user admin
*Dec  1 2026 01:53:36.815: %DUAL-5-NBRCHANGE: EIGRP-IPv4 100: Neighbor 192.168.12.2 (Ethernet0/2) is down: interface down
*Dec  1 2026 01:53:36.838: %SYS-5-CONFIG_I: Configured from console by admin on vty3 (172.20.20.1)
*Dec  1 2026 01:53:38.810: %LINK-5-CHANGED: Interface Ethernet0/2, changed state to administratively down
*Dec  1 2026 01:53:40.452: %LINEPROTO-5-UPDOWN: Line protocol on Interface Ethernet0/2, changed state to down
```
