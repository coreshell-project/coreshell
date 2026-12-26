#!/usr/bin/env python3
"""brief 入口自检:合成事件/账本,不碰真实事件流。"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from brief import brief_op, brief_all, render_op, render_all

checks = []
def chk(name, cond):
    checks.append((name, bool(cond)))

EV = [
    dict(type="core_call", op="COPY", route="code", ok=True,
         verified=True, domain_zone="in_domain", ts="t1"),
    dict(type="core_call", op="COPY", route="genome", ok=True,
         verified=False, domain_zone="edge", ts="t2"),
    dict(type="core_call", op="COPY", route="rejected", ok=False,
         verified=None, domain_zone="out_of_domain",
         error_kind="domain_reject", ts="t3"),
    dict(type="core_call", op="COPY", route="code", ok=True,
         verified=True, ts="t4"),  # 旧事件无 zone
    dict(type="core_call", op="SYM_COPY", route="genome", ok=True,
         verified=True, domain_zone="in_domain", ts="t5"),
    dict(type="core_call", op="NOPE_XYZ", route="rejected", ok=False,
         verified=None, domain_zone="not_applicable",
         error_kind="unknown_op", ts="t6"),
    dict(type="other", op="COPY", route="code", ok=True, verified=True),
]
ROAD = "- COPY 采用\n- SYM_COPY 关闭\n- 再提 COPY 一次\n"
REG = {"COPY": dict(type="genome", tier="序列", domain="d",
                    reliable="r", version=1, enabled=True,
                    side_effect="none", credit="基因组",
                    domain_dose=dict(in_domain="i", edge="e",
                                     out_of_domain="o")),
       "SORT": dict(type="genome")}

b = brief_op("COPY", events=EV, roadmap_text=ROAD, registry=REG)
chk("只数 core_call 且按 op 过滤", b["calls"] == 4 and b["ok"] == 3
    and b["rejected"] == 1)
chk("zone 分布含旧事件 unlabelled",
    b["zones"] == dict(in_domain=1, edge=1, out_of_domain=1,
                       unlabelled=1))
chk("route 分布", b["routes"] == dict(code=2, genome=1, rejected=1))
chk("verified 三分", b["verified"] == dict(true=2, false=1, none=1))
chk("最近拒绝带 error_kind/zone",
    b["recent_rejections"][-1]["error_kind"] == "domain_reject"
    and b["recent_rejections"][-1]["domain_zone"] == "out_of_domain")
chk("trust 按 route 分开且拒绝不记失败",
    b["trust"]["code@v1"]["success"] == 2
    and b["trust"]["genome@v1"]["failure"] == 1
    and "rejected@v1" not in b["trust"])
chk("账本词界匹配不误命中 SYM_COPY",
    b["roadmap"]["mentions"] == 2
    and all("SYM_COPY" not in m for m in b["roadmap"]["recent"]))
chk("registry 段带 domain_dose",
    b["registry"]["domain_dose"]["edge"] == "e")

u = brief_op("NOPE_XYZ", events=EV, roadmap_text=ROAD, registry=REG)
chk("未知 op 不报错且标无登记",
    u["registry"] is None and u["calls"] == 1
    and "无登记" in render_op(u))

a = brief_all(events=EV, registry=REG)
chk("总览总数与 zone 汇总", a["total_calls"] == 6
    and a["zones"]["in_domain"] == 2 and a["zones"]["unlabelled"] == 1)
chk("总览标未知 op 与从未调用核",
    any(r["op"] == "NOPE_XYZ" and not r["registered"] for r in a["ops"])
    and a["never_called"] == ["SORT"])
chk("渲染含自测口径警告", "自测" in render_op(b) and "自测" in render_all(a))

# op 名与登记 id 差一截(真数据 QUOTE vs QUOTE_CODE):按事件 core_id 对齐
ev2 = [dict(type="core_call", op="QUOTE", core_id="QUOTE_CODE",
            route="code", ok=True, verified=True,
            domain_zone="in_domain", ts="t7")]
reg2 = {"QUOTE_CODE": dict(type="code", tier="工具", domain="d",
                           reliable="r", version=1, enabled=True,
                           side_effect="read", credit="代码",
                           domain_dose=dict(in_domain="i"))}
q = brief_op("QUOTE", events=ev2, roadmap_text="", registry=reg2)
chk("QUOTE 按 core_id 对齐 QUOTE_CODE 登记",
    q["registry_id"] == "QUOTE_CODE" and q["registry"] is not None
    and "登记 id=QUOTE_CODE" in render_op(q))
a2 = brief_all(events=ev2, registry=reg2)
chk("总览别名核不算未知/从未调用",
    a2["ops"][0]["registered"] and a2["never_called"] == [])

bad = [n for n, ok in checks if not ok]
for n, ok in checks:
    print(("PASS " if ok else "FAIL ") + n)
print(f"{len(checks) - len(bad)}/{len(checks)}")
sys.exit(1 if bad else 0)
