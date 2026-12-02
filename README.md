# EIGRP Stub vs. Stub-Site Lab

Reproducible Containerlab + Cisco IOL lab proving how `eigrp stub` and `eigrp stub-site` bound EIGRP Queries at the hub and comparing route visibility across single-router and multi-router branches.

## The problem

A common hub-and-spoke / DMVPN pain point is a small routing change at a hub causing minutes of disruption across many branches.

Likely mechanism (a hypothesis the lab helps explain, not proven for any specific network):

1. A hub loses a route with no feasible successor and sends EIGRP Queries to every non-stub neighbor, fanning out to all spokes and routers behind them.
2. If any Reply is delayed or lost (busy CPU, lossy WAN link, distant router), the route stays Active until the 3-minute default active timer expires (Stuck-In-Active, SIA).
3. SIA resets the EIGRP neighbor adjacency, dropping and rebuilding every route through that neighbor.

Both `eigrp stub` and `eigrp stub-site` stop step 1 at the hub.

## Results at a glance

Measured when shutting the HUB1–HUB2 link (`Ethernet0/2`):

| Scenario | SPOKE Queries received | Can HUB1 learn SITE-R2 `10.4.0.0/24`? | Can SITE-R2 learn hub LANs? |
|---|---|---|---|
| S0 No stub (default) | 2 | yes | yes |
| S1 `eigrp stub` | 0 | no | no |
| S6 `eigrp stub-site 100:1` | 0 | yes | yes |

Interactive explainers (no install needed): [EIGRP Query step by step](https://yangwang-ccie.github.io/eigrp-stub-lab/query.html) · [stub vs stub-site scenarios](https://yangwang-ccie.github.io/eigrp-stub-lab/stub-site.html)

Full 7-scenario results, `SITE-R2` view, Trigger B (branch-side failure), and verbatim debug outputs are in [results/README.md](results/README.md).

## Topology

![Containerlab topology](docs/img/containerlab-topology.png)

Named-mode EIGRP AS `100` (`router eigrp LAB`) across four Cisco IOL routers (`IOS XE 26.02.1`, Containerlab `0.83`):

| Link | Subnet | Interfaces |
|---|---|---|
| HUB1 – HUB2 | `192.168.12.0/30` | HUB1 `Ethernet0/2`, HUB2 `Ethernet0/2` |
| HUB1 – SPOKE | `192.168.13.0/30` | HUB1 `Ethernet0/1`, SPOKE `Ethernet0/1` |
| HUB2 – SPOKE | `192.168.23.0/30` | HUB2 `Ethernet0/1`, SPOKE `Ethernet0/2` |
| SPOKE – SITE-R2 | `192.168.34.0/30` | SPOKE `Ethernet0/3`, SITE-R2 `Ethernet0/1` |

| Router | LAN prefixes |
|---|---|
| HUB1 | `10.1.0.0/24` (`Loopback100`) |
| HUB2 | `10.2.0.0/24` (`Loopback100`) |
| SPOKE | `10.3.10.0/24` (connected), `10.3.20.0/24` + `10.3.21.0/24` summarized as `10.3.20.0/23`, static `172.16.3.0/24` redistributed |
| SITE-R2 (internal branch router) | `10.4.0.0/24` (`Loopback100`) |

## Run it yourself

### Prerequisites

- Linux or WSL2 with Docker and [Containerlab](https://containerlab.dev/) (`0.83` used here)
- Cisco IOL XE image built into Docker via `vrnetlab` (`vrnetlab/cisco_iol:latest`). **IOL image is not included; get it from Cisco CML-Free yourself.**
- Python 3 with `pyATS` / `Genie` and `PyYAML` (if running automated verification)
- Note: [configs/](configs/) and [scripts/lab.py](scripts/lab.py) use `admin` / `admin` as **lab-only credentials** on the `clab-mgmt` VRF (`172.20.20.11`–`.14`).

### Steps

```bash
# 1. Import Cisco IOL XE from a CML-Free refplat ISO, archive, or binary
bash scripts/import-iol.sh "/path/to/iol-xe-xx-xx-xx.tar.gz"

# 2. Render configs (if needed) and deploy the 4-router Containerlab topology
bash scripts/run.sh build

# 3. Run the 7-scenario route advertisement & transit suite (S0..S6)
bash scripts/run.sh test

# 4. Optional: run the Query counter & debug evidence suite (S0, S1, S6 x Trigger A/B)
python3 scripts/qtest.py

# 5. Tear down the lab
bash scripts/run.sh destroy
```

## Which stub to use

| Branch design | Recommended configuration |
|---|---|
| One router, connected LANs only | `eigrp stub` or `eigrp stub connected` |
| One router + static / redistributed routes | `eigrp stub connected static` / `redistributed` |
| Default route only (hub holds statics to branch) | `eigrp stub receive-only` |
| Two hubs, selective backup transit allowed | `eigrp stub ... leak-map <MAP>` |
| Multiple routers inside branch / dual WAN | `eigrp stub-site <AS:ID>` + `stub-site wan-interface` |

## Gotchas

- **CML-Free 2.11 IOL archive format**: It ships as an OCI image archive with gzipped layers and a binary without a `.iol` suffix; [scripts/import-iol.sh](scripts/import-iol.sh) extracts the binary before invoking `make docker-image`.
- **Containerlab `cisco_iol` `startup-config` behavior**: Containerlab `0.83` replaces the entire default config with `startup-config` rather than merging it, so [configs/](configs/) and [scripts/lab.py](scripts/lab.py) include the full `clab-mgmt` VRF, SSH, and lab-only `admin`/`admin` plumbing.
- **IOS classful subnet header parsing**: `show ip route eigrp` prints single-subnet classful children without a prefix length (for example, `172.16.3.0` under `172.16.0.0/24 is subnetted`); [scripts/lab.py](scripts/lab.py) parses the mask from the header line.

## License

MIT License — `Yang Wang, CCIE`. See [LICENSE](LICENSE).
