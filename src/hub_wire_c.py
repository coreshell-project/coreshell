#!/usr/bin/env python3
"""AB 中枢接线子任务 C 原型: EN_PAST / ASM_EXEC / RS_MATCH。

边界(接口与文案都按这个说): 基因组只答码任务——给编码好的动词码预测
过去式型码、给指令码预测终值、给匹配臂码判定首命中臂的输出值。
它不能写程序、不能生成汇编/Rust 代码、没见过真实英文单词/汇编文本/
Rust 语法; 输入必须是下面登记的整数码, 超域拒绝, 不硬凑。

配置口径(查 ROADMAP 账本后定, 与 ab_hub 注册表旧登记有出入):
- EN_PAST: 现行 phonfeat (ab75/ab76, 200代 pop32, relchunk+语音ch3,
  lambda=0.10), 不是 ab44 的 100代pop16。PAST val_long 原分
  ab44 0.4454 / ab75 0.5147 / ab76 0.5507; 本轮种子300-301 重跑
  0.4345/0.5710 均值 0.5028。注: weights76/77 本已有 phonfeat
  winner, 本轮按任务单新种子重跑落盘 weights95 统一命名。
- ASM_EXEC: retr_qtemp (ab40, 100代 pop16, lambda=0.10)。
  EXEC val_long 原分 ab39 0.7532 / ab40 0.7846; 重跑种子302-303
  0.7407/0.7650 均值 0.7529。
- RS_MATCH: 现行 retr_matchgate_pop32 (ab47 采用, 100代 pop32,
  lambda=0, pattern ch3 比较结果门控), 不是 ab_hub 旧登记的
  retr_noaux。MATCH val_long 原分 retr_noaux ab45 0.3163 /
  ab47 0.4026, matchgate 0.6279, matchgate_pop32 0.6102;
  重跑种子304-305 0.6274/0.6245 均值 0.6260。
  matchgate 的 ch3(+1命中/+0.5通配/-1未命中)由中枢编码时算出,
  比较这一步功劳不全归基因组, 基因组做的是首命中选择。

用法:
  from hub_wire_c import call_c, REGISTRY_PATCH
  call_c("EN_PAST", {"verbs": [0,1,2,3,4,5,6], "query": 2})
  call_c("ASM_EXEC", {"program": [["MOV",3],["ADD",4],["SUB",1]]})
  call_c("RS_MATCH", {"pats": [1,-1,2], "outs": [0.2,0.7,0.4],
                      "scrut": 2})
  python3 hub_wire_c.py   # demo + 每档新种子100题 exact 实测
"""
import json
import os

import numpy as np

from ab_hub import hidden  # numpy 前向与训练 hidden_seq 同构(retr门控/relchunk)

HERE = os.path.dirname(os.path.abspath(__file__))

# EN 编码表(移植 loop_ab75 make_en): 动词类0-8, PAST 型码0-2,
# PHON 语音通道中心=型-1+每词偏移, 动词6为例外(听着像0型, 取2型)。
PAST = [1, 0, 2, 0, 2, 1, 2, 1, 0]
PHON = [0.15, -1.25, 1.20, -1.15, 1.10, -0.15, -0.85, 0.25, -1.30]
# ASM 编码表(移植 loop_ab40 make_asm): 操作码标量, 操作数 2*(k/9)-1,
# 读出 R/20。只支持 MOV 首条 + ADD/SUB, 无分支/循环(那是别的任务)。
OP = {"MOV": -0.8, "ADD": -0.4, "SUB": 0.0}

REGISTRY_PATCH = {
    "EN_PAST": dict(
        tier="英语过去式phonfeat(ab75/76现行,ab95重跑)",
        config="phonfeat", weights="weights95_winner.npz",
        seeds=(300, 301),
        domain="动词码0-8不重复3-7个含查询码;语音ch3由中枢按登记表编码;"
               "只答过去式型码0/1/2,不是真实英文单词",
        reliable="原分PAST val_long ab44(100代pop16)0.4454/ab75 0.5147/"
                 "ab76 0.5507;重跑(200代pop32)0.4345/0.5710均值0.5028;"
                 "100题exact L7=63/100,L4=70/100(随机33);trust=ok子集40/63未校准;"
                 "弱,型码三选一勿当查表用",
        wired=True),
    "ASM_EXEC": dict(
        tier="汇编执行预测retr_qtemp(ab40,ab96重跑)",
        config="retr_qtemp", weights="weights96_winner.npz",
        seeds=(302, 303),
        domain="指令码:首条MOV+ADD/SUB共3-8条,操作数0-9;只预测终值R,"
               "不能写汇编程序,无CMP/LOOP/BRANCH",
        reliable="原分EXEC val_long ab39 0.7532/ab40 0.7846;"
                 "重跑(100代pop16)0.7407/0.7650均值0.7529;"
                 "100题exact 8条=7/100,5条=12/100;trust=ok子集1/14不可信;"
                 "R^2高但整数exact崩,只可当粗估计,勿当执行器",
        wired=True),
    "RS_MATCH": dict(
        tier="Rust匹配首命中matchgate_pop32(ab47现行,ab97重跑)",
        config="retr_matchgate_pop32", weights="weights97_winner.npz",
        seeds=(304, 305),
        domain="匹配臂码2-6臂:pats -1通配或0-5,outs 0.05-0.95,scrut 0-5,"
               "须有命中臂;只判定首命中臂输出,不能写Rust代码;"
               "ch3比较结果由中枢编码,功劳打折",
        reliable="原分MATCH val_long retr_noaux ab45 0.3163/ab47 0.4026,"
                 "matchgate 0.6279,matchgate_pop32 0.6102;"
                 "重跑(100代pop32)0.6274/0.6245均值0.6260;"
                 "100题exact 6臂=38/100,3臂=78/100;trust=ok子集21/56(6臂)未校准",
        wired=True),
}

_CACHE = {}


def _predict(op, X):
    """双种子基因组前向, 返回每种子输出位标量列表。"""
    reg = REGISTRY_PATCH[op]
    if reg["weights"] not in _CACHE:
        _CACHE[reg["weights"]] = np.load(os.path.join(HERE, reg["weights"]))
    z = _CACHE[reg["weights"]]
    raws = []
    for seed in reg["seeds"]:
        pre = f"{reg['config']}/{op}/{seed}"
        p = {k[len(pre) + 8:]: z[k] for k in z.files
             if k.startswith(pre + "/params/")}
        H = hidden(p, X)
        A = np.concatenate([H, np.ones(H.shape[:2] + (1,))], axis=2)
        raws.append(float((A @ z[pre + "/w"])[0, -1]))
    return raws


def _snap(raw, cands):
    c = np.asarray(cands, float)
    i = int(np.argmin(np.abs(c - raw)))
    return i, float(c[i]), float(abs(c[i] - raw))


def _finish(op, raws, snap_i, snapped, err, agree, verified,
            trust_err_max, reliability, extra):
    trust = "ok" if (agree and err <= trust_err_max) else "low"
    out = dict(ok=True, op=op, raw=[round(r, 4) for r in raws],
               snapped=snapped, snap_err=round(err, 4),
               seeds_agree=bool(agree), verified=bool(verified),
               verified_meaning="只验性质(候选集/可达界内),不保证答对",
               trust=trust, trust_note="双种子一致+snap_err,100题实测未校准,"
               "trust=ok不比基线准,勿据此采信",
               reliability=reliability)
    out.update(extra)
    if trust == "low" or not verified:
        out["recommendation"] = "trust低或验算门未过,回退代码/LLM直算,勿采信"
    return out


def _call_en(task):
    verbs = task.get("verbs")
    q = task.get("query")
    if (not isinstance(verbs, (list, tuple)) or not 3 <= len(verbs) <= 7
            or len(set(verbs)) != len(verbs)
            or any(not isinstance(v, int) or not 0 <= v <= 8 for v in verbs)
            or q not in verbs):
        return dict(ok=False, error="verbs须3-7个不重复动词码0-8且含query码;"
                                    "真实英文单词不在域内")
    T = len(verbs) + 2
    X = np.zeros((1, T, 6))
    for t, c in enumerate(verbs):  # 动词 token: ch2角色 + ch3语音
        X[0, t] = [2 * (c / 8) - 1, 1, 1, PHON[c], 0, 0]
    X[0, len(verbs)] = [2 * (q / 8) - 1, 1, 0, PHON[q], 1, 0]
    X[0, len(verbs) + 1, 5] = 1
    raws = _predict("EN_PAST", X)
    cands = [0.0, 0.5, 1.0]
    i, snapped, err = _snap(float(np.mean(raws)), cands)
    agree = _snap(raws[0], cands)[0] == _snap(raws[1], cands)[0]
    return _finish("EN_PAST", raws, i, i, err, agree, i in (0, 1, 2),
                   0.15, "low",
                   dict(code=i, note="过去式型码0/1/2,三选一;例外词6靠语音"
                                     "通道会误导,弱分如实标"))


def _call_asm(task):
    prog = task.get("program")
    if (not isinstance(prog, (list, tuple)) or not 3 <= len(prog) <= 8
            or any(not isinstance(s, (list, tuple)) or len(s) != 2
                   for s in prog)
            or prog[0][0] != "MOV"
            or any(s[0] not in ("ADD", "SUB") for s in prog[1:])
            or any(not isinstance(s[1], int) or not 0 <= s[1] <= 9
                   for s in prog)):
        return dict(ok=False, error="program须3-8条:[MOV,k]后接ADD/SUB,"
                                    "k为0-9整数;只预测终值,不能写程序,"
                                    "CMP/LOOP不在此档")
    T = len(prog) * 2 + 1
    X = np.zeros((1, T, 6))
    for j, (op, k) in enumerate(prog):
        X[0, 2 * j] = [OP[op], 1, 1, 0, 0, 0]
        X[0, 2 * j + 1] = [2 * (k / 9) - 1, 1, 0, 1, 0, 0]
    X[0, -1, 5] = 1
    raws = _predict("ASM_EXEC", X)
    # 吸附到整数R; 验算门只查可达界(不执行程序算答案)
    lo = hi = prog[0][1]
    for op, k in prog[1:]:
        lo, hi = (lo, hi + k) if op == "ADD" else (lo - k, hi)
    snapped_r = [int(round(r * 20)) for r in raws]
    est = float(np.mean(raws)) * 20
    snapped = int(round(est))
    return _finish("ASM_EXEC", raws, snapped, snapped,
                   abs(est - snapped) / 20.0, snapped_r[0] == snapped_r[1],
                   lo <= snapped <= hi, 0.25 / 20.0, "low",
                   dict(R=snapped, estimate_R=round(est, 3),
                        reachable=[lo, hi],
                        note="终值预测,不是执行器;8条长程序exact弱"))


def _call_rs(task):
    pats, outs, scrut = task.get("pats"), task.get("outs"), task.get("scrut")
    if (not isinstance(pats, (list, tuple))
            or not isinstance(outs, (list, tuple))
            or len(pats) != len(outs) or not 2 <= len(pats) <= 6
            or any(not isinstance(p, int) or not -1 <= p <= 5 for p in pats)
            or any(not isinstance(o, (int, float)) or not 0.05 <= o <= 0.95
                   for o in outs)
            or not isinstance(scrut, int) or not 0 <= scrut <= 5
            or not any(p in (scrut, -1) for p in pats)):
        return dict(ok=False, error="pats/outs等长2-6臂,pats -1或0-5,"
                                    "outs 0.05-0.95,scrut 0-5且须有命中臂;"
                                    "只判定首命中,不能写Rust代码")
    T = len(pats) * 2 + 2
    X = np.zeros((1, T, 6))
    for j, (p, o) in enumerate(zip(pats, outs)):
        # pattern token ch2 + ch3比较结果(matchgate,中枢算); out token ch3角色
        X[0, 2 * j] = [-1.2 if p < 0 else 2 * (p / 5.0) - 1, 1, 1,
                       0.5 if p < 0 else 1.0 if p == scrut else -1.0, 0, 0]
        X[0, 2 * j + 1] = [2 * float(o) - 1, 1, 0, 1, 0, 0]
    X[0, -2] = [2 * (scrut / 5.0) - 1, 1, 0, 0, 1, 0]
    X[0, -1, 5] = 1
    raws = _predict("RS_MATCH", X)
    i, snapped, err = _snap(float(np.mean(raws)), list(outs))
    agree = _snap(raws[0], list(outs))[0] == _snap(raws[1], list(outs))[0]
    close = min((abs(outs[a] - outs[b]) for a in range(len(outs))
                 for b in range(a + 1, len(outs))), default=1.0)
    return _finish("RS_MATCH", raws, i, snapped, err, agree,
                   snapped in list(outs), 0.05, "low",
                   dict(arm=i, value=snapped,
                        note="首命中臂判定;ch3比较结果中枢编码,功劳打折;"
                             "outs过近(<0.05)吸附不可靠"))


_CALLS = {"EN_PAST": _call_en, "ASM_EXEC": _call_asm, "RS_MATCH": _call_rs}


def call_c(op, task):
    """op in EN_PAST/ASM_EXEC/RS_MATCH; task 为码任务 dict(见模块头)。"""
    if op not in _CALLS:
        return dict(ok=False, error=f"hub_wire_c 只接 {sorted(_CALLS)},"
                                    f"没有 {op},拒绝硬凑")
    if not isinstance(task, dict):
        return dict(ok=False, error="task须为dict码任务")
    return _CALLS[op](task)


# ---------------- 端到端实测: 新种子100题/档(val_long口径+val口径) ----
def _gen(op, rng, long_):
    """与原 make_* 同分布生成一题及真值(真值只供实测,不进 call_c)。"""
    if op == "EN_PAST":
        L = 7 if long_ else 4
        verbs = [int(v) for v in rng.choice(9, L, replace=False)]
        q = int(verbs[rng.integers(L)])
        return {"verbs": verbs, "query": q}, PAST[q]
    if op == "ASM_EXEC":
        L = 8 if long_ else 5
        prog = [["MOV", int(rng.integers(0, 10))]]
        for _ in range(L - 1):
            prog.append([str(rng.choice(["ADD", "SUB"])),
                         int(rng.integers(0, 10))])
        R = prog[0][1]
        for o, k in prog[1:]:
            R = R + k if o == "ADD" else R - k
        return {"program": prog}, R
    na = 6 if long_ else 3
    scrut = int(rng.integers(6))
    pats = [int(rng.integers(6)) if rng.random() < 0.8 else -1
            for _ in range(na)]
    if not any(p in (scrut, -1) for p in pats):
        pats[-1] = -1
    outs = [float(rng.uniform(0.05, 0.95)) for _ in range(na)]
    arm = next(k for k, p in enumerate(pats) if p in (scrut, -1))
    return {"pats": pats, "outs": outs, "scrut": scrut}, arm


def evaluate(n=100, seed=20261225):
    """每档 n 题: exact / trust=ok子集exact / 双种子一致率。"""
    out = {}
    for op in ("EN_PAST", "ASM_EXEC", "RS_MATCH"):
        out[op] = {}
        for label, long_ in (("val_long", True), ("val", False)):
            rng = np.random.default_rng(seed + 1000 * ("EN_PAST","ASM_EXEC","RS_MATCH").index(op) + (0 if long_ else 500))
            exact = agree = trust_n = trust_exact = 0
            abs_err = 0.0
            for _ in range(n):
                task, truth = _gen(op, rng, long_)
                r = call_c(op, task)
                got = r["code"] if op == "EN_PAST" else \
                    r["R"] if op == "ASM_EXEC" else r["arm"]
                ok = int(got == truth)
                scale = 2 if op == "EN_PAST" else 20 if op == "ASM_EXEC" else 1
                truth_raw = truth / scale if op != "RS_MATCH" else task["outs"][truth]
                abs_err += abs(float(np.mean(r["raw"])) - truth_raw) * scale
                exact += ok
                agree += int(r["seeds_agree"])
                if r["trust"] == "ok":
                    trust_n += 1
                    trust_exact += ok
            out[op][label] = dict(
                n=n, exact=exact, exact_rate=round(exact / n, 3),
                seeds_agree=agree, trust_ok_n=trust_n,
                trust_ok_exact=trust_exact,
                mae=round(abs_err / n, 3))
    return out


if __name__ == "__main__":
    for op, task in [
            ("EN_PAST", {"verbs": [0, 1, 2, 3, 4, 5, 6], "query": 2}),
            ("ASM_EXEC", {"program": [["MOV", 3], ["ADD", 4], ["SUB", 1],
                                      ["ADD", 2], ["SUB", 5]]}),
            ("RS_MATCH", {"pats": [1, -1, 2], "outs": [0.2, 0.7, 0.4],
                          "scrut": 2}),
            ("ASM_EXEC", {"program": [["LOOP", 3]]})]:
        print(op, json.dumps(call_c(op, task), ensure_ascii=False))
    print(json.dumps(evaluate(), ensure_ascii=False, indent=1))
