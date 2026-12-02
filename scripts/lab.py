r"""EIGRP stub / stub-site lab. Named mode everywhere (Containerlab + Cisco IOL).

  python lab.py render     # write topology + startup configs to ../topology and ../configs
  python lab.py build      # containerlab deploy
  python lab.py test       # run scenarios S0..S6 on SPOKE, verify on HUB1, write report
  python lab.py destroy    # tear down

Topology (logical):
        HUB1 (10.1.0.0/24) ---- HUB2 (10.2.0.0/24)
             \                  /
       WAN  SPOKE(H1)   SPOKE(H2)  WAN     <- stub / stub-site configured on SPOKE
                     | LAN
                  SITE-R2 (10.4.0.0/24)    <- second router inside the branch site
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

LAB = "eigrp-stub"
SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
TOPO_DIR = REPO_ROOT / "topology"
CONFIGS_DIR = REPO_ROOT / "configs"
TOPO = TOPO_DIR / f"{LAB}.clab.yml"
OUT = REPO_ROOT / "reports"
IOL_IMAGE = os.environ.get("IOL_IMAGE", "vrnetlab/cisco_iol:latest")

# In Containerlab, IOL Ethernet0/0 is the management port, so data links start at 0/1.
I = dict(
    H1_SP="Ethernet0/1", H1_H2="Ethernet0/2",
    H2_SP="Ethernet0/1", H2_H1="Ethernet0/2",
    SP_H1="Ethernet0/1", SP_H2="Ethernet0/2", SP_R2="Ethernet0/3",
    R2_SP="Ethernet0/1",
)
LINKS = [
    ("HUB1", "H1_SP", "SPOKE", "SP_H1"),
    ("HUB2", "H2_SP", "SPOKE", "SP_H2"),
    ("HUB1", "H1_H2", "HUB2", "H2_H1"),
    ("SPOKE", "SP_R2", "SITE-R2", "R2_SP"),
]
MGMT = {"HUB1": "172.20.20.11", "HUB2": "172.20.20.12", "SPOKE": "172.20.20.13", "SITE-R2": "172.20.20.14"}
AF = ["router eigrp LAB", "address-family ipv4 unicast autonomous-system 100"]


def eigrp(rid, networks, extra=""):
    nets = "\n".join(f"  network {n}" for n in networks)
    return (f"router eigrp LAB\n address-family ipv4 unicast autonomous-system 100\n  eigrp router-id {rid}\n"
            f"{nets}\n{extra} exit-address-family\n")


CONFIGS = {
    "HUB1": f"""hostname HUB1
interface Loopback0
 ip address 1.1.1.1 255.255.255.255
interface Loopback100
 ip address 10.1.0.1 255.255.255.0
interface {I['H1_SP']}
 description to SPOKE
 ip address 192.168.13.1 255.255.255.252
 no shutdown
interface {I['H1_H2']}
 description to HUB2
 ip address 192.168.12.1 255.255.255.252
 no shutdown
""" + eigrp("1.1.1.1", ["1.1.1.1 0.0.0.0", "10.1.0.0 0.0.0.255", "192.168.12.0 0.0.0.3", "192.168.13.0 0.0.0.3"]),
    "HUB2": f"""hostname HUB2
interface Loopback0
 ip address 2.2.2.2 255.255.255.255
interface Loopback100
 ip address 10.2.0.1 255.255.255.0
interface {I['H2_SP']}
 description to SPOKE
 ip address 192.168.23.1 255.255.255.252
 no shutdown
interface {I['H2_H1']}
 description to HUB1
 ip address 192.168.12.2 255.255.255.252
 no shutdown
""" + eigrp("2.2.2.2", ["2.2.2.2 0.0.0.0", "10.2.0.0 0.0.0.255", "192.168.12.0 0.0.0.3", "192.168.23.0 0.0.0.3"]),
    "SPOKE": f"""hostname SPOKE
interface Loopback0
 ip address 3.3.3.3 255.255.255.255
interface Loopback10
 description connected LAN
 ip address 10.3.10.1 255.255.255.0
interface Loopback20
 ip address 10.3.20.1 255.255.255.0
interface Loopback21
 ip address 10.3.21.1 255.255.255.0
interface {I['SP_H1']}
 description WAN to HUB1
 ip address 192.168.13.2 255.255.255.252
 no shutdown
interface {I['SP_H2']}
 description WAN to HUB2
 ip address 192.168.23.2 255.255.255.252
 no shutdown
interface {I['SP_R2']}
 description LAN to SITE-R2
 ip address 192.168.34.1 255.255.255.252
 no shutdown
ip route 172.16.3.0 255.255.255.0 Null0
ip prefix-list HUB2-LAN seq 5 permit 10.2.0.0/24
route-map LEAK permit 10
 match ip address prefix-list HUB2-LAN
""" + eigrp("3.3.3.3", ["3.3.3.3 0.0.0.0", "10.3.0.0 0.0.255.255", "192.168.13.0 0.0.0.3", "192.168.23.0 0.0.0.3", "192.168.34.0 0.0.0.3"],
            f"""  af-interface {I['SP_H1']}
   summary-address 10.3.20.0 255.255.254.0
  exit-af-interface
  af-interface {I['SP_H2']}
   summary-address 10.3.20.0 255.255.254.0
  exit-af-interface
  topology base
   redistribute static metric 10000 100 255 1 1500
  exit-af-topology
"""),
    "SITE-R2": f"""hostname SITE-R2
interface Loopback0
 ip address 4.4.4.4 255.255.255.255
interface Loopback100
 description site LAN behind SPOKE
 ip address 10.4.0.1 255.255.255.0
interface {I['R2_SP']}
 description to SPOKE
 ip address 192.168.34.2 255.255.255.252
 no shutdown
""" + eigrp("4.4.4.4", ["4.4.4.4 0.0.0.0", "10.4.0.0 0.0.0.255", "192.168.34.0 0.0.0.3"]),
}

P_CONN, P_SUM, P_STATIC, P_SITE, P_HUB2 = "10.3.10.0/24", "10.3.20.0/23", "172.16.3.0/24", "10.4.0.0/24", "10.2.0.0/24"
SPOKE_FROM_HUB1 = "192.168.13.2"
ANY = "ANY"   # observe only
STUB_SITE = ["eigrp stub-site 100:1",
             f"af-interface {I['SP_H1']}", "stub-site wan-interface", "exit-af-interface",
             f"af-interface {I['SP_H2']}", "stub-site wan-interface", "exit-af-interface"]
RESET = ["no eigrp stub", "no eigrp stub-site 100:1",
         f"af-interface {I['SP_H1']}", "no stub-site wan-interface", "exit-af-interface",
         f"af-interface {I['SP_H2']}", "no stub-site wan-interface", "exit-af-interface"]
SCENARIOS = [
    ("S0", "no stub (baseline)", [],
     {P_CONN: True, P_SUM: True, P_STATIC: True, P_SITE: True, "transit": True, "stub_flag": None}),
    ("S1", "eigrp stub (default = connected summary)", ["eigrp stub"],
     {P_CONN: True, P_SUM: True, P_STATIC: False, P_SITE: False, "transit": False, "stub_flag": "CONNECTED SUMMARY"}),
    ("S2", "eigrp stub connected", ["eigrp stub connected"],
     {P_CONN: True, P_SUM: False, P_STATIC: False, P_SITE: False, "transit": False, "stub_flag": "CONNECTED"}),
    ("S3", "eigrp stub connected static", ["eigrp stub connected static"],
     {P_CONN: True, P_SUM: False, P_STATIC: True, P_SITE: False, "transit": False, "stub_flag": "CONNECTED STATIC"}),
    ("S4", "eigrp stub receive-only", ["eigrp stub receive-only"],
     {P_CONN: False, P_SUM: False, P_STATIC: False, P_SITE: False, "transit": False, "stub_flag": "RECEIVE-ONLY"}),
    ("S5", "eigrp stub connected summary leak-map LEAK", ["eigrp stub connected summary leak-map LEAK"],
     {P_CONN: True, P_SUM: True, P_STATIC: False, P_SITE: False, "transit": True, "stub_flag": "CONNECTED SUMMARY LEAKMAP"}),
    ("S6", "eigrp stub-site 100:1 + wan-interface on both WAN uplinks", STUB_SITE,
     {P_CONN: True, P_SUM: True, P_STATIC: True, P_SITE: True, "transit": False, "stub_flag": ANY}),
]
OBSERVE = ["10.3.20.0/24", "10.3.21.0/24"]   # summary components: suppressed even when summary isn't advertised?


# containerlab 0.83 uses a cisco_iol startup-config as the WHOLE config (no merge with its default),
# so we must carry the mgmt plumbing ourselves: mgmt VRF on e0/0, lab-only admin/admin, SSH.
MGMT_BASE = """vrf definition clab-mgmt
 address-family ipv4
 exit-address-family
username admin privilege 15 secret admin
ip domain name lab
crypto key generate rsa modulus 2048
ip ssh version 2
line vty 0 4
 login local
 transport input ssh
 exec-timeout 0 0
interface Ethernet0/0
 description clab-mgmt
 vrf forwarding clab-mgmt
 ip address {ip} 255.255.255.0
 no shutdown
ip route vrf clab-mgmt 0.0.0.0 0.0.0.0 172.20.20.1
"""


def render():
    TOPO_DIR.mkdir(parents=True, exist_ok=True)
    CONFIGS_DIR.mkdir(parents=True, exist_ok=True)
    nodes = []
    for name, cfg in CONFIGS.items():
        hn, _, rest = cfg.partition("\n")
        (CONFIGS_DIR / f"{name}.cfg").write_text(
            f"{hn}\n{MGMT_BASE.format(ip=MGMT[name])}{rest}\nend\n", encoding="utf-8"
        )
        nodes.append(
            f"    {name}:\n      kind: cisco_iol\n      image: {IOL_IMAGE}\n"
            f"      mgmt-ipv4: {MGMT[name]}\n      startup-config: ../configs/{name}.cfg\n"
        )
    links = "".join(f'    - endpoints: ["{a}:{I[ai]}", "{b}:{I[bi]}"]\n' for a, ai, b, bi in LINKS)
    TOPO.write_text(
        f"name: {LAB}\nmgmt:\n  network: clab\n  ipv4-subnet: 172.20.20.0/24\n"
        f"topology:\n  nodes:\n{''.join(nodes)}  links:\n{links}",
        encoding="utf-8",
    )
    print("rendered", TOPO)


def build():
    render()
    subprocess.run(["sudo", "containerlab", "deploy", "-t", str(TOPO), "--reconfigure"], check=True)


def destroy():
    subprocess.run(["sudo", "containerlab", "destroy", "-t", str(TOPO), "--cleanup"], check=False)


def testbed():
    import yaml
    from genie.testbed import load
    OUT.mkdir(parents=True, exist_ok=True)
    # Containerlab IOL lab-only credentials (admin/admin) on the local docker network.
    tb = {
        "testbed": {"name": LAB, "credentials": {"default": {"username": "admin", "password": "admin"}}},
        "devices": {
            n: {"os": "iosxe", "type": "router", "platform": "iol",
                "connections": {"cli": {"protocol": "ssh", "ip": ip}}}
            for n, ip in MGMT.items()
        },
    }
    p = OUT / "testbed.yaml"
    p.write_text(yaml.safe_dump(tb), encoding="utf-8")
    return load(str(p))


def eigrp_routes(dev):
    out = dev.execute("show ip route eigrp")
    routes, cur, hdr_len = {}, None, None
    for line in out.splitlines():
        # "172.16.0.0/24 is subnetted, 1 subnets" -> children are printed WITHOUT /len
        h = re.match(r"^\s*\d+\.\d+\.\d+\.\d+/(\d+) is subnetted", line)
        if h:
            hdr_len = h.group(1)
            continue
        if re.match(r"^\s*\d+\.\d+\.\d+\.\d+/\d+ is variably subnetted", line):
            hdr_len = None
            continue
        m = re.match(r"^D(?:\s+EX)?\s+(\d+\.\d+\.\d+\.\d+)(/\d+)?", line.strip())
        if m:
            cur = m.group(1) + (m.group(2) or (f"/{hdr_len}" if hdr_len else ""))
        via = re.search(r"via (\d+\.\d+\.\d+\.\d+)", line)
        if cur and via:
            routes.setdefault(cur, set()).add(via.group(1))
    return out, routes


def wait_neighbors(dev, n, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        out = dev.execute("show ip eigrp neighbors")
        if len(re.findall(r"^\d+\s+\d+\.\d+\.\d+\.\d+", out, re.M)) >= n:
            return True
        time.sleep(5)
    return False


def conf(dev, lines):
    """Configure, tolerating '% Invalid' for reset lines that don't apply to the current state."""
    dev.configure(lines, error_pattern=[])


def test():
    run_dir = OUT / dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True)
    tb = testbed()
    hub1, spoke = tb.devices["HUB1"], tb.devices["SPOKE"]
    for d in (hub1, spoke):
        d.connect(log_stdout=False, learn_hostname=True, init_config_commands=[])
    if not wait_neighbors(hub1, 2):
        print("WARNING: HUB1 does not have 2 EIGRP neighbors yet")
    results = []
    for sid, title, stub_lines, expect in SCENARIOS:
        print(f"== {sid} {title}", flush=True)
        conf(spoke, AF + RESET)
        if stub_lines:
            conf(spoke, AF + stub_lines)
        time.sleep(5)
        wait_neighbors(hub1, 2)
        time.sleep(15)
        raw = {"spoke_cfg": spoke.execute("show running-config | section router eigrp")}
        raw["hub1_nbr_detail"] = hub1.execute("show ip eigrp neighbors detail")
        raw["hub1_routes"], routes = eigrp_routes(hub1)
        from_spoke = {p for p, nh in routes.items() if SPOKE_FROM_HUB1 in nh}
        # transit: cut HUB1-HUB2; does HUB1 still reach HUB2's LAN via SPOKE?
        conf(hub1, [f"interface {I['H1_H2']}", "shutdown"])
        time.sleep(20)
        raw["hub1_routes_link_down"], routes_down = eigrp_routes(hub1)
        transit = SPOKE_FROM_HUB1 in routes_down.get(P_HUB2, set())
        conf(hub1, [f"interface {I['H1_H2']}", "no shutdown"])
        wait_neighbors(hub1, 2)
        time.sleep(10)
        m = re.search(r"Stub Peer Advertising \(\s*([A-Z\- ]+?)\s*\) Routes", raw["hub1_nbr_detail"])
        if not m:   # receive-only prints "Receive-Only Peer Advertising (No) Routes"
            m = re.search(r"(RECEIVE-ONLY)(?= PEER ADVERTISING)", raw["hub1_nbr_detail"].upper())
        got = {
            P_CONN: P_CONN in from_spoke, P_SUM: P_SUM in from_spoke,
            P_STATIC: P_STATIC in from_spoke, P_SITE: P_SITE in from_spoke,
            "transit": transit, "stub_flag": m.group(1) if m else None,
        }
        checks = {k: got[k] == v for k, v in expect.items() if v != ANY}
        row = {
            "id": sid, "title": title, "stub_lines": stub_lines, "expect": expect, "got": got,
            "pass": all(checks.values()), "diff": [k for k, ok in checks.items() if not ok],
            "suppressing_queries": "Suppressing queries" in raw["hub1_nbr_detail"],
            "observe": {p: p in from_spoke for p in OBSERVE},
        }
        results.append(row)
        for k, v in raw.items():
            (run_dir / f"{sid}_{k}.txt").write_text(v, encoding="utf-8")
        print(json.dumps({k: row[k] for k in ("pass", "diff", "got", "suppressing_queries", "observe")}, ensure_ascii=False), flush=True)
    conf(spoke, AF + RESET)
    (run_dir / "versions.txt").write_text(spoke.execute("show version | include Version|uptime"), encoding="utf-8")
    for d in (hub1, spoke):
        d.disconnect()
    (run_dir / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    yn = lambda b: "yes" if b else "no"
    md = [
        "| Scenario | SPOKE config | connected | summary | static | SITE-R2 prefix | Transit via SPOKE on hub link down | Neighbor detail | Suppressing queries | Match |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        g = r["got"]
        cfg = "; ".join(l for l in r["stub_lines"] if l.startswith("eigrp")) or "(none)"
        md.append(
            f"| {r['id']} | `{cfg}` | {yn(g[P_CONN])} | {yn(g[P_SUM])} | {yn(g[P_STATIC])} | {yn(g[P_SITE])} | {yn(g['transit'])} | "
            f"{g['stub_flag'] or '—'} | {yn(r['suppressing_queries'])} | {'pass' if r['pass'] else 'fail: ' + ','.join(r['diff'])} |"
        )
    (run_dir / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    print("report:", run_dir)


if __name__ == "__main__":
    {"render": render, "build": build, "test": test, "destroy": destroy}[sys.argv[1]]()
