#!/usr/bin/env python3
"""改核/改路由前 brief(SIM 借鉴⑤,2026-12-26 落地)。

改一个核或它的路由之前先跑:`python3 ab_hub.py brief <OP>`(不带 OP 给
全核总览)。一页看全四件事,免得凭记忆改:
  1. registry 登记:type/tier/domain/reliable/domain_dose 三档/版本/副作用;
  2. 事件流实况:调用数、route 分布、domain_zone 分布(旧事件无 zone
     字段标 unlabelled,不事后猜)、verified 成/败/无结论;
  3. trust 后验(每 route 一条,口径同 trust_belief:拒绝不记失败);
  4. 最近拒绝(error_kind/zone/时间)+ ROADMAP 账本里点名该 op 的条目
     (词界匹配,COPY 不误命中 SYM_COPY;只给条数与最近 3 条截断,
     全文回账本翻——brief 是入口不是账本副本)。
只读:不写事件、不改 registry。事件流大头是自测,数字是管线读数
不是生产负载,与 trust_belief/coreness 同一口径,输出里明说。
未知 op 不报错:registry 段标无登记,事件段照常汇总(拒绝也留痕)。
"""
import collections, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from event_stream import read_events
from trust_belief import beliefs

REGISTRY = os.path.join(HERE, "registry.json")
ROADMAP = os.path.join(os.path.dirname(HERE), "ROADMAP.md")
ZONES = ("in_domain", "edge", "out_of_domain", "not_applicable",
         "unlabelled")


def _registry():
    try:
        data = json.load(open(REGISTRY, encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    cores = data.get("cores", data) if isinstance(data, dict) else data
    if isinstance(cores, dict):
        return cores
    return {c["id"]: c for c in cores if isinstance(c, dict) and "id" in c}


def _roadmap_mentions(op, text):
    pat = re.compile(r"(?<![A-Z0-9_])" + re.escape(op) + r"(?![A-Z0-9_])")
    hits = [ln.strip() for ln in text.splitlines() if pat.search(ln)]
    return hits


def brief_op(op, events=None, roadmap_text=None, registry=None):
    if events is None:
        events = read_events()
    if roadmap_text is None:
        try:
            roadmap_text = open(ROADMAP, encoding="utf-8").read()
        except OSError:
            roadmap_text = ""
    if registry is None:
        registry = _registry()
    evs = [e for e in events
           if e.get("type") == "core_call" and e.get("op") == op]
    zones = collections.Counter(e.get("domain_zone") or "unlabelled"
                                for e in evs)
    routes = collections.Counter(e.get("route") or "unlabelled" for e in evs)
    errors = collections.Counter(e["error_kind"] for e in evs
                                 if e.get("error_kind"))
    recent_rej = [dict(ts=e.get("ts"), error_kind=e.get("error_kind"),
                       route=e.get("route"),
                       domain_zone=e.get("domain_zone"))
                  for e in evs if not e.get("ok")][-5:]
    trust = {f"{route}@v{ver}": p
             for (o, route, ver), p in beliefs(events).items()
             if o == op}
    mentions = _roadmap_mentions(op, roadmap_text)
    reg = registry.get(op)
    reg_id = op if reg is not None else None
    if reg is None:
        # op 名与登记 id 可能差一截(QUOTE 调用 vs QUOTE_CODE 登记):
        # 用事件里实际出现的 core_id 对齐,不硬编码别名表。
        for e in evs:
            cid = e.get("core_id")
            if cid in registry:
                reg, reg_id = registry[cid], cid
                break
    return dict(
        op=op, registry_id=reg_id,
        registry=(None if reg is None else dict(
            type=reg.get("type"), tier=reg.get("tier"),
            domain=reg.get("domain"), reliable=reg.get("reliable"),
            domain_dose=reg.get("domain_dose"), version=reg.get("version"),
            enabled=reg.get("enabled"), side_effect=reg.get("side_effect"),
            credit=reg.get("credit"))),
        calls=len(evs),
        ok=sum(1 for e in evs if e.get("ok")),
        rejected=sum(1 for e in evs if not e.get("ok")),
        routes=dict(routes),
        zones={z: zones.get(z, 0) for z in ZONES if zones.get(z)},
        verified=dict(
            true=sum(1 for e in evs if e.get("verified") is True),
            false=sum(1 for e in evs if e.get("verified") is False),
            none=sum(1 for e in evs if e.get("verified") is None)),
        error_kinds=dict(errors),
        recent_rejections=recent_rej,
        trust=trust,
        roadmap=dict(mentions=len(mentions),
                     recent=[m[:240] for m in mentions[-3:]]),
    )


def brief_all(events=None, registry=None):
    if events is None:
        events = read_events()
    if registry is None:
        registry = _registry()
    evs = [e for e in events if e.get("type") == "core_call"]
    ops = collections.Counter(e.get("op") for e in evs if e.get("op"))
    zones = collections.Counter(e.get("domain_zone") or "unlabelled"
                                for e in evs)
    errors = collections.Counter(e["error_kind"] for e in evs
                                 if e.get("error_kind"))
    rows = []
    for op, n in ops.most_common():
        sub = [e for e in evs if e.get("op") == op]
        rows.append(dict(
            op=op, calls=n,
            ok=sum(1 for e in sub if e.get("ok")),
            rejected=sum(1 for e in sub if not e.get("ok")),
            verified_false=sum(1 for e in sub
                               if e.get("verified") is False),
            registered=op in registry or any(
                e.get("core_id") in registry for e in sub)))
    return dict(total_calls=len(evs), registered_cores=len(registry),
                zones={z: zones.get(z, 0) for z in ZONES if zones.get(z)},
                error_kinds=dict(errors), ops=rows,
                never_called=sorted(
                    set(registry) - set(ops)
                    - {e["core_id"] for e in evs
                       if e.get("core_id") in registry}))


def render_op(b):
    lines = [f"== brief {b['op']} =="]
    reg = b["registry"]
    if reg is None:
        lines.append("registry: 无登记(未知 op 或未入库;事件痕迹如下)")
    else:
        alias = (f"(登记 id={b['registry_id']},与 op 名不同)"
                 if b.get("registry_id") not in (None, b["op"]) else "")
        lines.append(f"registry{alias}: type={reg['type']} "
                     f"tier={reg['tier']} "
                     f"v{reg['version']} enabled={reg['enabled']} "
                     f"side_effect={reg['side_effect']} "
                     f"credit={reg['credit']}")
        lines.append(f"  domain: {reg['domain']}")
        lines.append(f"  reliable: {reg['reliable']}")
        dose = reg.get("domain_dose") or {}
        for k in ("in_domain", "edge", "out_of_domain"):
            if dose.get(k):
                lines.append(f"  dose.{k}: {dose[k]}")
    lines.append(f"事件: 调用{b['calls']} ok{b['ok']} 拒绝{b['rejected']} "
                 f"route={b['routes']} zone={b['zones']}")
    v = b["verified"]
    lines.append(f"  verified 真{v['true']}/假{v['false']}/无结论{v['none']}"
                 + (f" error_kinds={b['error_kinds']}"
                    if b["error_kinds"] else ""))
    for route, p in sorted(b["trust"].items()):
        lines.append(f"  trust[{route}]: n={p['n']} "
                     f"成{p['success']}/败{p['failure']} mean={p['mean']} "
                     f"CI90={p['ci90']} {p['status']}")
    if b["recent_rejections"]:
        lines.append("  最近拒绝:")
        for r in b["recent_rejections"]:
            lines.append(f"    {r['ts']} {r['error_kind']} "
                         f"route={r['route']} zone={r['domain_zone']}")
    lines.append(f"账本: ROADMAP 点名 {b['roadmap']['mentions']} 条,最近:")
    for m in b["roadmap"]["recent"]:
        lines.append(f"  {m}")
    lines.append("注:事件流大头是自测调用,以上是管线读数非生产负载;"
                 "改核/改路由前再翻账本全文核对采用线与关闭记录。")
    return "\n".join(lines)


def render_all(b):
    lines = [f"== brief 全核总览 == 注册核{b['registered_cores']} "
             f"事件调用{b['total_calls']} zone={b['zones']} "
             f"error_kinds={b['error_kinds']}",
             f"{'op':16s} {'调用':>5s} {'ok':>5s} {'拒绝':>5s} "
             f"{'验假':>5s}  登记"]
    for r in b["ops"]:
        lines.append(f"{r['op']:16s} {r['calls']:5d} {r['ok']:5d} "
                     f"{r['rejected']:5d} {r['verified_false']:5d}  "
                     f"{'有' if r['registered'] else '无(未知op)'}")
    if b["never_called"]:
        lines.append(f"从未被调用的注册核({len(b['never_called'])}): "
                     + " ".join(b["never_called"]))
    lines.append("单核详情:python3 ab_hub.py brief <OP>;"
                 "事件流大头是自测,非生产负载。")
    return "\n".join(lines)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--json"]
    as_json = "--json" in sys.argv[1:]
    if args:
        out = brief_op(args[0].upper())
        print(json.dumps(out, ensure_ascii=False, indent=1) if as_json
              else render_op(out))
    else:
        out = brief_all()
        print(json.dumps(out, ensure_ascii=False, indent=1) if as_json
              else render_all(out))
