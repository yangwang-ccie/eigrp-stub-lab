"""Query-scope evidence: 3 SPOKE configs x 2 triggers, counters + debug + events."""
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab

NAMES = ("HUB1", "HUB2", "SPOKE", "SITE-R2")
out_dir = lab.OUT / ("query-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
out_dir.mkdir(parents=True)
tb = lab.testbed()
D = {n: tb.devices[n] for n in NAMES}
for d in D.values():
    d.connect(log_stdout=False, learn_hostname=True, init_exec_commands=["terminal length 0"], init_config_commands=[])
    d.configure(["logging buffered 400000 debugging", "no logging console", "service timestamps debug datetime msec"], error_pattern=[])
    d.execute("debug eigrp packets query reply")
brief = D["SITE-R2"].execute("show ip interface brief")
m = re.search(r"^(\S+)\s+10\.4\.0\.\d+", brief, re.M)
R2_LAN = m.group(1)
print("SITE-R2 LAN interface:", R2_LAN, flush=True)


def traffic(d):
    o = d.execute("show ip eigrp traffic")
    r = {}
    for k, pat in (("q", r"Queries sent/received:\s*(\d+)/(\d+)"), ("r", r"Replies sent/received:\s*(\d+)/(\d+)")):
        mm = re.search(pat, o)
        r[k + "_sent"], r[k + "_rcvd"] = int(mm.group(1)), int(mm.group(2))
    return r


def settle():
    time.sleep(8)
    lab.wait_neighbors(D["SPOKE"], 3)
    lab.wait_neighbors(D["HUB1"], 2)
    time.sleep(20)


def run_trigger(tag, dev, intf):
    for d in D.values():
        d.execute("clear logging")
    before = {n: traffic(D[n]) for n in NAMES}
    dev.configure([f"interface {intf}", "shutdown"])
    time.sleep(15)
    after = {n: traffic(D[n]) for n in NAMES}
    logs = {}
    for n in NAMES:
        lg = D[n].execute("show logging")
        (out_dir / f"{tag}_{n}_debug.txt").write_text(lg, encoding="utf-8")
        ev = [l.strip() for l in lg.splitlines() if re.search(r"EIGRP: (Sending|Received|Enqueueing) (QUERY|REPLY)", l)]
        logs[n] = ev
    for n in ("HUB1", "SPOKE", "SITE-R2"):
        (out_dir / f"{tag}_{n}_events.txt").write_text(D[n].execute("show ip eigrp events"), encoding="utf-8")
    hub1_routes = sorted(lab.eigrp_routes(D["HUB1"])[1])
    dev.configure([f"interface {intf}", "no shutdown"])
    settle()
    delta = {n: {k: after[n][k] - before[n][k] for k in before[n]} for n in NAMES}
    return {"delta": delta, "debug": logs, "hub1_routes_during": hub1_routes}


CONFIGS = (("S0", "no stub", []), ("S1", "eigrp stub", ["eigrp stub"]), ("S6", "eigrp stub-site 100:1", lab.STUB_SITE))
results = []
try:
    for sid, title, lines in CONFIGS:
        lab.conf(D["SPOKE"], lab.AF + lab.RESET)
        if lines:
            lab.conf(D["SPOKE"], lab.AF + lines)
        settle()
        for trig, dev, intf, desc in (
            ("A", D["HUB1"], lab.I["H1_H2"], "HUB1-HUB2 link down (hub-side loss)"),
            ("B", D["SITE-R2"], R2_LAN, "SITE-R2 LAN down (branch-side loss)"),
        ):
            res = run_trigger(f"{sid}_{trig}", dev, intf)
            res.update(config=sid, title=title, trigger=trig, trigger_desc=desc)
            results.append(res)
            dl = res["delta"]
            print(
                f"{sid} {trig}: " + " | ".join(
                    f"{n} Qs/Qr {dl[n]['q_sent']}/{dl[n]['q_rcvd']} Rs/Rr {dl[n]['r_sent']}/{dl[n]['r_rcvd']}"
                    for n in NAMES
                ),
                flush=True,
            )
finally:
    lab.conf(D["SPOKE"], lab.AF + lab.RESET)
    lab.conf(D["SPOKE"], lab.AF + lab.STUB_SITE)
    for n, intf in (("HUB1", lab.I["H1_H2"]), ("SITE-R2", R2_LAN)):
        D[n].configure([f"interface {intf}", "no shutdown"])
    for d in D.values():
        d.execute("undebug all")
    settle()
    print(
        "restored: SPOKE stub-site; HUB1 sees:",
        [l.strip() for l in D["HUB1"].execute("show ip eigrp neighbors detail").splitlines() if "Stub" in l],
    )
(out_dir / "results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
print("OUT", out_dir)
