#!/usr/bin/env python3
"""trust belief 后验(SIM 借鉴①,2026-12-26 02:15 定版顺序落地)。

每核可靠性从静态标签改 Beta 后验:事件流里 verified=True 记一次成功、
verified=False 记一次失败,先验 Beta(1,1) 弱先验不预设结论。
拒绝(domain/profile/permission/unknown)不记失败——域外拒绝是正确行为,
不是不可靠;ok 但 verified=None 是无验算结论,不记证据,只计数。
键是 (op, route, version):同一 op 的代码核与基因组核是两个核、
同一核不同版本也是两个核,后验分开算,旧版证据不冒充新版
(2026-12-26 生命周期接口;无 version 的旧事件按 v1 记)。

Chow 式证据门(借鉴②):证据 n<8 状态=insufficient,不给路由建议、
不凭几条自测改路由。建议只在决定性时给:备选路 90% CI 下界 > 当前路
上界且两边 n>=8。保证层优先于经验后验:code/lookup 路是域内 exact
保证,后验再低也不自动降级到基因组(那是保证层问题,要查代码不是换路);
后验能触发的只有 genome->code 建议与 genome 低后验回退建议。
注意:现事件流大头是自测调用,后验读数是管线验证不是生产可靠性,
真实调用积累后才当数读——与 coreness 同一口径。
"""
import collections, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from event_stream import read_events

MIN_EVIDENCE = 8          # Chow 门:少于此不给路由建议
PRIOR = (1.0, 1.0)        # Beta 弱先验


def _betacf(a, b, x):
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    if abs(d) < 1e-300:
        d = 1e-300
    d = 1.0 / d
    h = d
    for m in range(1, 201):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-300:
            d = 1e-300
        c = 1.0 + aa / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-300:
            d = 1e-300
        c = 1.0 + aa / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-12:
            break
    return h


def _betainc(a, b, x):
    """正则化不完全 Beta I_x(a,b)。"""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                  + a * math.log(x) + b * math.log(1 - x))
    if x < (a + 1) / (a + b + 2):
        return bt * _betacf(a, b, x) / a
    return 1 - bt * _betacf(b, a, 1 - x) / b


def _beta_quantile(a, b, q):
    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if _betainc(a, b, mid) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def posterior(success, failure):
    a, b = PRIOR[0] + success, PRIOR[1] + failure
    n = success + failure
    return dict(success=success, failure=failure, n=n,
                mean=round(a / (a + b), 4),
                ci90=[round(_beta_quantile(a, b, 0.05), 4),
                      round(_beta_quantile(a, b, 0.95), 4)],
                status="sufficient" if n >= MIN_EVIDENCE
                       else "insufficient_evidence")


def beliefs(events=None):
    """{(op, route, version): posterior+unverified_calls}。
    只数 core_call 事件;旧事件无 core_version 按 v1。"""
    if events is None:
        events = read_events()
    agg = collections.defaultdict(lambda: [0, 0, 0])  # 成功/失败/无结论
    for e in events:
        if e.get("type") != "core_call" or not e.get("op"):
            continue
        route = e.get("route")
        if route in (None, "rejected"):
            continue  # 拒绝不是不可靠证据
        cell = agg[(e["op"], route, e.get("core_version") or 1)]
        if e.get("verified") is True:
            cell[0] += 1
        elif e.get("verified") is False:
            cell[1] += 1
        elif e.get("ok"):
            cell[2] += 1
    out = {}
    for (op, route, version), (s, f, u) in agg.items():
        p = posterior(s, f)
        p.update(op=op, route=route, version=version, unverified_calls=u)
        out[(op, route, version)] = p
    return out


def belief_for(op, route, version=1, events=None):
    return beliefs(events).get(
        (op, route, version),
        dict(posterior(0, 0), op=op, route=route, version=version,
             unverified_calls=0))


def route_advice(op, current_route, version=1, events=None):
    """决定性证据才建议;证据不足或保证层路由返回 None(不挪门柱)。"""
    if current_route in ("code", "lookup", "router", "compiled"):
        return None  # exact 保证层不被经验后验降级
    allb = beliefs(events)
    cur = allb.get((op, current_route, version))
    if not cur or cur["n"] < MIN_EVIDENCE:
        return None
    for (o, route, ver), alt in allb.items():
        if o == op and ver == version \
                and route in ("code", "lookup", "compiled") \
                and alt["n"] >= MIN_EVIDENCE \
                and alt["ci90"][0] > cur["ci90"][1]:
            return (f"trust后验决定性:{route}路 CI90下界{alt['ci90'][0]}"
                    f" > {current_route}路上界{cur['ci90'][1]}"
                    f"(n={alt['n']}/{cur['n']}),建议默认走{route}路")
    if cur["ci90"][1] < 0.5:
        return (f"trust后验低:{current_route}路 CI90上界{cur['ci90'][1]}<0.5"
                f"(n={cur['n']}),建议回退/人工复核,勿直接采信")
    return None


if __name__ == "__main__":
    rows = sorted(beliefs().values(),
                  key=lambda p: (p["op"], p["route"], p["version"]))
    print(f"{'op':16s} {'route':8s} {'n':>4s} {'成/败':>8s} "
          f"{'mean':>6s}  CI90            状态")
    for p in rows:
        print(f"{p['op']:16s} {p['route']:8s} {p['n']:4d} "
              f"{p['success']:3d}/{p['failure']:<4d} {p['mean']:6.3f}  "
              f"[{p['ci90'][0]:.3f},{p['ci90'][1]:.3f}]  {p['status']}"
              + (f"  无结论{p['unverified_calls']}"
                 if p["unverified_calls"] else ""))
    print("注:事件流大头是自测调用,后验是管线验证读数,非生产可靠性。")
