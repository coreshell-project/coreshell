#!/usr/bin/env python3
"""trust belief 自检:后验数学/Chow门/决定性建议/拒绝不记失败/中枢集成。"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
from trust_belief import posterior, beliefs, route_advice

def ev(op, route, verified, ok=True):
    return dict(type="core_call", op=op, route=route,
                verified=verified, ok=ok)

checks = []
def chk(name, cond):
    checks.append((name, bool(cond)))

p = posterior(9, 1)
chk("Beta(10,2) mean=0.8333", abs(p["mean"] - 10/12) < 1e-3)
chk("CI90 含 mean 且有序", p["ci90"][0] < p["mean"] < p["ci90"][1])
chk("n=10 sufficient", p["status"] == "sufficient")
chk("n=5 insufficient(Chow门)", posterior(5, 0)["status"]
    == "insufficient_evidence")
chk("先验 CI90=[0.05,0.95]", posterior(0, 0)["ci90"] == [0.05, 0.95])

evs = ([ev("X", "genome", False)] * 20 + [ev("X", "code", True)] * 20
       + [ev("X", "rejected", None, ok=False)] * 50
       + [ev("Y", "genome", None)] * 7)
b = beliefs(evs)
chk("拒绝不记失败", b[("X", "genome", 1)]["failure"] == 20
    and ("X", "rejected", 1) not in b)
chk("无结论只计数不记证据", b[("Y", "genome", 1)]["n"] == 0
    and b[("Y", "genome", 1)]["unverified_calls"] == 7)
adv = route_advice("X", "genome", events=evs)
chk("决定性 genome->code 建议", adv and "建议默认走code路" in adv)
chk("保证层 code 不被后验降级", route_advice("X", "code", events=evs) is None)
few = [ev("Z", "genome", False)] * 5 + [ev("Z", "code", True)] * 20
chk("证据不足不建议(Chow)", route_advice("Z", "genome", events=few) is None)
low = [ev("W", "genome", False)] * 12
chk("低后验回退建议", "回退" in (route_advice("W", "genome", events=low) or ""))

vevs = ([dict(type="core_call", op="V", route="lifecycle",
               verified=True, ok=True, core_version=1)] * 10
        + [dict(type="core_call", op="V", route="lifecycle",
                verified=False, ok=True, core_version=2)] * 3)
vb = beliefs(vevs)
chk("版本隔离:v1/v2 后验分开", vb[("V", "lifecycle", 1)]["success"] == 10
    and vb[("V", "lifecycle", 2)]["failure"] == 3
    and vb[("V", "lifecycle", 2)]["success"] == 0)

import ab_hub
r = ab_hub.call({"op": "COPY", "values": [0.2, 0.9, 0.4]})
chk("中枢结果带 trust_belief", r.get("ok")
    and r.get("trust_belief", {}).get("op") == "COPY"
    and r["trust_belief"]["route"] == "code")
r2 = ab_hub.call({"op": "NOPE_XYZ"})
chk("拒绝结果不附后验", not r2.get("ok") and "trust_belief" not in r2)

bad = [n for n, ok in checks if not ok]
for n, ok in checks:
    print(("ok  " if ok else "FAIL"), n)
print(f"{len(checks)-len(bad)}/{len(checks)}")
sys.exit(1 if bad else 0)
