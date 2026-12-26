#!/usr/bin/env python3
"""coreness(核化率)试算:可执行子任务中由核完成且验算通过的比例。

三档:精确核(code/lookup 路由 ok)/基因组核(genome 路由 ok)/
未完成(拒绝、验算不过、未知 op)。配套:路由命中率、验算通过率、
回退/拒绝率。转述错误率需编码侧标注,事件流暂无此字段,不编造。
用法:
  python3 cores/coreness.py            # 读 cores/events.jsonl(新事件流)
  python3 cores/coreness.py --hub-log  # 旧 ab_hub_log.jsonl 试算(标注缺失如实报)
注意:日志里大头是自测/批量验证调用,不是真实工作负载;
试算只验管线,核化率要等真实调用积累后再读。
"""
import json, os, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from event_stream import read_events


def report(rows, label):
    # rows: list of dict(route, ok, verified, error_kind)
    n = len(rows)
    if not n:
        print(f"{label}: 无事件"); return
    exact = sum(1 for r in rows if r["ok"] and r["route"] in ("code", "lookup"))
    genome = sum(1 for r in rows if r["ok"] and r["route"] == "genome")
    router = sum(1 for r in rows if r["ok"] and r["route"] == "router")
    unlabelled = sum(1 for r in rows if r["ok"] and r["route"] is None)
    failed = sum(1 for r in rows if not r["ok"])
    ver_true = sum(1 for r in rows if r["verified"] is True)
    ver_false = sum(1 for r in rows if r["verified"] is False)
    unknown_op = sum(1 for r in rows if r.get("error_kind") == "unknown_op")
    pct = lambda x: f"{x} ({x/n:.1%})"
    print(f"== {label} n={n} ==")
    print(f"coreness 精确核(code/lookup ok): {pct(exact)}")
    print(f"coreness 基因组核(genome ok):    {pct(genome)}")
    print(f"路由器直答 ok:                    {pct(router)}")
    if unlabelled:
        print(f"ok 但无 route 标注(旧日志):       {pct(unlabelled)}  <- 分档不可靠")
    print(f"未完成(拒绝/失败):                {pct(failed)}")
    print(f"路由命中率(非 unknown_op):        {pct(n-unknown_op)}")
    if ver_true + ver_false:
        print(f"验算通过率(有验算结论的):         {ver_true}/{ver_true+ver_false} "
              f"({ver_true/(ver_true+ver_false):.1%})")
    kinds = collections.Counter(r.get("error_kind") for r in rows if not r["ok"])
    if kinds:
        print("拒绝分类:", dict(kinds))


def from_events():
    evs = [e for e in read_events() if e.get("type") == "core_call"]
    return [dict(route=e.get("route"), ok=bool(e.get("ok")),
                 verified=e.get("verified"),
                 error_kind=e.get("error_kind")) for e in evs]


def from_hub_log():
    path = os.path.join(os.path.dirname(HERE), "ab_hub_log.jsonl")
    rows = []
    for line in open(path, encoding="utf-8"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        r = e.get("result", {})
        src = r.get("source") or ""
        if src == "code_core":
            route = "code"
        elif src == "hub_mapping":
            route = "lookup"
        elif src.startswith("ab_genome"):
            route = "genome"
        else:
            route = None  # 旧日志未标注,不猜
        err = r.get("error", "")
        kind = ("unknown_op" if "注册表没有" in err else
                "domain_reject" if r.get("ok") is False else None)
        rows.append(dict(route=route, ok=bool(r.get("ok")),
                         verified=r.get("verified"), error_kind=kind))
    return rows


if __name__ == "__main__":
    if "--hub-log" in sys.argv:
        report(from_hub_log(), "旧中枢日志试算 ab_hub_log.jsonl")
    else:
        report(from_events(), "事件流 cores/events.jsonl")
