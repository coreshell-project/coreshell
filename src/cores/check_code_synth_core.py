#!/usr/bin/env python3
"""CODE_SYNTH 核自检:合成+未见例泛化+CEGIS+库复用+ASK 路由+域外拒绝
+条件分支/字符串/列表/fold/并行分片/自动抽宏/布尔谓词。"""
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


# 9 条件分支:奇偶守卫 + 阈值分段,未见例泛化
held_total = [0, 0]
def synth_task(name, truth, spec_in, held_in, **kw):
    spec = [[[x], truth(x)] for x in spec_in]
    held = [[[x], truth(x)] for x in held_in if x not in spec_in]
    r = call({"op": "CODE_SYNTH", "examples": spec,
              "verify_examples": held, **kw})
    held_total[0] += r.get("heldout_passed", 0)
    held_total[1] += len(held)
    chk(name, r.get("ok") and r["heldout_passed"] == len(held),
        f"{r.get('code')} held={r.get('heldout_passed')}/{len(held)}")
    return r

rng2 = random.Random(20261226)
synth_task("条件分支奇偶翻转未见例全过",
           lambda x: x if x % 2 == 0 else -x, list(range(-5, 6)),
           [rng2.randint(-99, 99) for _ in range(200)])
synth_task("条件分支阈值分段未见例全过",
           lambda x: x + 10 if x > 0 else x - 10, list(range(-5, 6)),
           [rng2.randint(-99, 99) for _ in range(200)],
           consts=[0, 1, 2, 3, 10])

# 10 列表 map/filter/fold/前缀和
import math
synth_task("列表 map 平方 fold 求和未见例全过",
           lambda xs: sum(v * v for v in xs),
           [[1, 2], [3], [], [0, 5], [-2, 2], [1, 1, 1]],
           [[rng2.randint(-9, 9) for _ in range(rng2.randint(0, 6))]
            for _ in range(200)])
synth_task("列表 filter 偶数 fold 乘积未见例全过",
           lambda xs: math.prod([v for v in xs if v % 2 == 0]),
           [[2, 3], [4, 5, 6], [1, 3], [], [2, 2], [-4, 3]],
           [[rng2.randint(-4, 4) for _ in range(rng2.randint(0, 4))]
            for _ in range(200)])
synth_task("列表前缀和未见例全过",
           lambda xs: [sum(xs[:i + 1]) for i in range(len(xs))],
           [[1, 2, 3], [5], [], [0, 0], [-1, 2]],
           [[rng2.randint(-9, 9) for _ in range(rng2.randint(0, 6))]
            for _ in range(200)])
synth_task("列表 map 翻倍 filter 正数未见例全过",
           lambda xs: [v * 2 for v in xs if v > 0],
           [[1, -2, 3], [0, 5], [], [-1], [2, 2]],
           [[rng2.randint(-9, 9) for _ in range(rng2.randint(0, 6))]
            for _ in range(200)])
synth_task("列表 count_even 未见例全过",
           lambda xs: sum(1 for v in xs if v % 2 == 0),
           [[1, 2, 3], [2, 4], [], [1, 3], [0]],
           [[rng2.randint(-9, 9) for _ in range(rng2.randint(0, 7))]
            for _ in range(200)])

# 11 字符串原语
synth_task("字符串反转大写未见例全过",
           lambda s: s[::-1].upper(), ["ab", "cat", "x", "Hello", ""],
           ["".join(rng2.choice("abcXYZ ")
                    for _ in range(rng2.randint(0, 8)))
            for _ in range(200)])
synth_task("字符串拼接自身未见例全过",
           lambda s: s + s, ["a", "ab", "cat", ""],
           ["".join(rng2.choice("abc")
                    for _ in range(rng2.randint(0, 6)))
            for _ in range(200)])
print(f"新题组未见例合计 {held_total[0]}/{held_total[1]}")

# 12 类型域外拒绝
for name, task in [
        ("混合类型", {"examples": [[[1], 1], [["a"], 2], [[3], 3]]}),
        ("列表含字符串", {"examples": [[[[1, "a"]], 1], [[[2]], 2],
                                       [[[3]], 3]]}),
        ("workers 超限", {"examples": [[[0], 1], [[1], 3], [[2], 5]],
                           "workers": 99})]:
    r = call(dict(task, op="CODE_SYNTH"))
    chk(f"域外拒绝:{name}", not r.get("ok"), r.get("error"))

# 13 并行分片:workers=4 结果与串行同 size 且验算过(不比墙钟,机器核数不一)
import time
sys.path.insert(0, HERE)
from code_synth_core import synth_int
ex = [((x,), (x % 2) * 10 + x // 2) for x in range(8)]
t0 = time.time()
r1 = synth_int(ex, max_size=9, consts=(0, 1, 2, 3, 10), primitives=())
t1 = time.time()
r4 = synth_int(ex, max_size=9, consts=(0, 1, 2, 3, 10), primitives=(),
               workers=4)
t2 = time.time()
chk("并行分片 workers=4 合成同 size",
    bool(r1) and bool(r4) and r1[1] == r4[1] == 9,
    f"serial {t1 - t0:.2f}s {r1} / workers4 {t2 - t1:.2f}s {r4}")
r = call({"op": "CODE_SYNTH",
          "examples": [[[x], (x % 2) * 10 + x // 2] for x in range(8)],
          "verify_examples": [[[x], (x % 2) * 10 + x // 2]
                              for x in range(20, 70)],
          "consts": [0, 1, 2, 3, 10], "workers": 4})
chk("中枢 workers=4 调用未见例全过",
    r.get("ok") and r["heldout_passed"] == 50 and r["workers"] == 4,
    r.get("code"))

# 14 自动抽宏:临时库登记两程序,高频子树抽宏并复用
import json
import shutil
tmp_lib = "/tmp/synth_lib_check.json"
shutil.copy(os.path.join(HERE, "synth_library.json"), tmp_lib)
r = call({"op": "CODE_SYNTH",
          "examples": [[[x], (x % 2) + 3] for x in range(6)],
          "register_name": "parity+3", "library_path": tmp_lib})
chk("register_name 登记并抽宏",
    r.get("ok") and r["registered_name"] == "parity+3"
    and any(m["template"] == "({} % 2)" for m in r["macros_extracted"]),
    f"{r.get('code')} macros={r.get('macros_extracted')}")
with open(tmp_lib, encoding="utf-8") as fh:
    lib = json.load(fh)
chk("宏落盘 _macros", any(m["template"] == "({} % 2)"
                           for m in lib.get("_macros", [])))
r = call({"op": "CODE_SYNTH", "name": "parity+3",
          "apply_inputs": [[7], [8]], "library_path": tmp_lib})
chk("登记程序复用直取", r.get("ok") and r["outputs"] == [4, 3],
    r.get("code"))


# 15 布尔谓词合成:比较/成员/回文/全称量词/有序,未见例泛化
pred_total = [0, 0]
def pred_task(name, spec, held):
    held = [h for h in held if h[0] not in [e[0] for e in spec]]
    r = call({"op": "CODE_SYNTH", "examples": spec,
              "verify_examples": held})
    pred_total[0] += r.get("heldout_passed", 0)
    pred_total[1] += len(held)
    chk(name, r.get("ok") and r.get("out_type") == "bool"
        and r["heldout_passed"] == len(held),
        f"{r.get('code')} held={r.get('heldout_passed')}/{len(held)}")
    return r

rng3 = random.Random(20261226)
pred_task("谓词偶数判定未见例全过",
          [[[x], x % 2 == 0] for x in range(-4, 6)],
          [[[x], x % 2 == 0]
           for x in [rng3.randint(-99, 99) for _ in range(200)]])
pred_task("谓词正偶数复合未见例全过",
          [[[x], x > 0 and x % 2 == 0] for x in range(-5, 8)],
          [[[x], x > 0 and x % 2 == 0]
           for x in [rng3.randint(-99, 99) for _ in range(200)]])
pred_task("谓词字符串回文未见例全过",
          [[[s], s == s[::-1]] for s in ["aba", "ab", "aa", "abc", ""]],
          [[[s], s == s[::-1]] for s in
           ["".join(rng3.choice("ab")
                    for _ in range(rng3.randint(0, 7)))
            for _ in range(200)]])
pred_task("谓词列表有序未见例全过",
          [[[xs], xs == sorted(xs)]
           for xs in [[1, 2], [2, 1], [], [1, 1, 2], [3, 2, 1]]],
          [[[xs], xs == sorted(xs)] for xs in
           [[rng3.randint(-5, 9) for _ in range(rng3.randint(0, 6))]
            for _ in range(200)]])
pred_task("谓词全偶数未见例全过",
          [[[xs], all(v % 2 == 0 for v in xs)]
           for xs in [[2, 4], [2, 3], [], [0], [1]]],
          [[[xs], all(v % 2 == 0 for v in xs)] for xs in
           [[rng3.randint(-6, 6) for _ in range(rng3.randint(0, 5))]
            for _ in range(200)]])
pred_task("谓词双变量大于未见例全过",
          [[[a, b], a > b]
           for a, b in [(1, 2), (3, 1), (2, 2), (5, -1), (-3, -4)]],
          [[[a, b], a > b] for a, b in
           [(rng3.randint(-20, 20), rng3.randint(-20, 20))
            for _ in range(200)]])
pred_task("谓词成员包含未见例全过",
          [[[a, xs], a in xs] for a, xs in
           [(1, [1, 2]), (3, [1, 2]), (0, []), (2, [2, 2]),
            (-1, [1, -1])]],
          [[[a, xs], a in xs] for a, xs in
           [(rng3.randint(-3, 5),
             [rng3.randint(-3, 5) for _ in range(rng3.randint(0, 5))])
            for _ in range(200)]])
print(f"谓词题组未见例合计 {pred_total[0]}/{pred_total[1]}")
r = call({"op": "ASK",
          "q": "合成程序 0->true,1->false,2->true,3->false"})
chk("ASK 谓词题型路由代码核", r.get("ok")
    and r.get("route") == "代码核" and "% 2" in (r.get("code") or ""),
    r.get("answer"))
r = call({"op": "CODE_SYNTH",
          "examples": [[[True], 1], [[False], 0], [[True], 1]]})
chk("域外拒绝:布尔作输入", not r.get("ok"), r.get("error"))

print(f"{n[0] - len(fails)}/{n[0]} code_synth_core OK")
sys.exit(1 if fails else 0)
