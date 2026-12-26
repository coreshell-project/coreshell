#!/usr/bin/env python3
"""CODE_SYNTH 核自检:合成+未见例泛化+CEGIS+库复用+ASK 路由+域外拒绝。"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import ab_hub

ab_hub.LOG = "/tmp/ab_hub_check.log"
fails = []
n = [0]


def chk(name, cond, extra=""):
    n[0] += 1
    print(("PASS " if cond else "FAIL ") + name, extra)
    if not cond:
        fails.append(name)


def call(task):
    return ab_hub.call(task)


# 1 基本合成+未见例+apply
r = call({"op": "CODE_SYNTH",
          "examples": [[[0], 1], [[1], 3], [[2], 5], [[5], 11]],
          "verify_examples": [[[3], 7], [[-2], -3]],
          "apply_inputs": [[10], [100]]})
chk("合成 2x+1 未见例验过 apply 对",
    r.get("ok") and r["verified"] and r["heldout_passed"] == 2
    and r["outputs"] == [21, 201], r.get("code"))

# 2 未见输入泛化:8 例合成 clamp,200 未见例验算门
rng = random.Random(20261226)
truth = lambda x: max(0, min(3, x))
spec = [[[x], truth(x)] for x in (-9, -3, -1, 0, 1, 2, 3, 7)]
held = [[[x], truth(x)] for x in
        [rng.randint(-50, 50) for _ in range(200)]]
held = [h for h in held if h[0][0] not in (-9, -3, -1, 0, 1, 2, 3, 7)]
r = call({"op": "CODE_SYNTH", "examples": spec, "verify_examples": held})
chk("clamp 未见例泛化全过(CEGIS)",
    r.get("ok") and r["heldout_passed"] == len(held) >= 190,
    f"{r.get('code')} rounds={r.get('cegis_rounds')} "
    f"held={r.get('heldout_passed')}/{len(held)}")

# 3 双变量
r = call({"op": "CODE_SYNTH",
          "examples": [[[1, 2], 1], [[3, 1], 2], [[0, 5], 5],
                       [[-1, -4], 3], [[7, 7], 0]],
          "verify_examples": [[[10, 3], 7], [[2, 9], 7]]})
chk("双变量 abs(x-y) 合成", r.get("ok") and r["heldout_passed"] == 2,
    r.get("code"))

# 4 库复用直取
r = call({"op": "CODE_SYNTH", "name": "clamp(x,0,3)",
          "apply_inputs": [[-100], [2], [99]]})
chk("库复用 clamp 直取", r.get("ok") and r["library_reused"]
    and r["outputs"] == [0, 2, 3], r.get("code"))

# 5 库宏加速组合题
truth2 = lambda x: (x % 2) * 10 + x // 2
spec = [[[x], truth2(x)] for x in range(8)]
held = [[[x], truth2(x)] for x in range(20, 70)]
r = call({"op": "CODE_SYNTH", "examples": spec, "verify_examples": held,
          "consts": [0, 1, 2, 3, 10]})
chk("组合题 x%2*10+x//2 未见例全过",
    r.get("ok") and r["heldout_passed"] == 50, r.get("code"))

# 6 ASK 路由
r = call({"op": "ASK", "q": "合成程序 0->1,1->3,2->5,5->11"})
chk("ASK 合成题型路由代码核", r.get("ok") and r.get("route") == "代码核"
    and "合成程序" in (r.get("answer") or ""), r.get("answer"))
r = call({"op": "ASK", "q": "写一个程序"})
chk("ASK 开放写程序仍拒绝不代答", r.get("route") == "不在域内")

# 7 profile exact/calc 放行,text 拒绝
base = {"op": "CODE_SYNTH",
        "examples": [[[0], 0], [[1], 1], [[2], 4], [[3], 9]]}
for prof, want in (("exact", True), ("calc", True), ("text", False)):
    r = call(dict(base, profile=prof))
    chk(f"profile={prof} {'放行' if want else '拒绝'}",
        bool(r.get("ok")) == want, r.get("error", r.get("code")))

# 8 域外拒绝组
bad_cases = [
    ("例子太少", {"examples": [[[0], 1], [[1], 3]]}),
    ("非整数", {"examples": [[[0], 1], [[1], 3], [[2.5], 6]]}),
    ("例子矛盾", {"examples": [[[0], 1], [[0], 2], [[1], 3]]}),
    ("未见例与规格重叠冒充泛化",
     {"examples": [[[0], 1], [[1], 3], [[2], 5]],
      "verify_examples": [[[1], 3]]}),
    ("库名不存在", {"name": "nope(x)"}),
    ("max_size 超限", {"examples": [[[0], 1], [[1], 3], [[2], 5]],
                       "max_size": 99}),
    ("无 examples 无 name", {}),
]
for name, task in bad_cases:
    r = call(dict(task, op="CODE_SYNTH"))
    chk(f"域外拒绝:{name}", not r.get("ok"), r.get("error"))
r = call(dict(base, core="genome"))
chk("core=genome 拒绝无对照", not r.get("ok"))

print(f"{n[0] - len(fails)}/{n[0]} code_synth_core OK")
sys.exit(1 if fails else 0)
