#!/usr/bin/env python3
"""AB 中枢接线子任务 B: TOOLCALL / VERIFY / BLOCK_JUDGE 独立模块。

不改 ab_hub.py;主 agent 集成时把 call_b 路由进 call()、把
REGISTRY_PATCH 并进 REGISTRY 即可。真基因组前向,无查表/代码直算冒充:
call_b 只编码任务单 -> 双种子基因组前向 -> 吸附合法值集 -> 性质验算门。
验算门只查性质(输出在合法集内),不查正确性;正确性看 trust/reliable
的实测口径。测试里的真值由测试采样器(checker)算,不进 call_b。

架构核对(与 ab_hub.hidden 的差异):
- 技能档(loop_ab60_skill, skill_fresh): 与 ab_hub.hidden
  content=("all",8.0), slot=False, lt_diff=True 完全一致
  (retrieval 内容加成 -8*diff^2*keyflag(ch2)、qonly 门 ch4/ch5、
  relchunk、lt 缩放、差分注意力;无 slot 通道)。
  本模块自带等价前向 _hidden_skill,不依赖 ab_hub。
  复现验证: seed110 原 val_long split 上 TOOLCALL score 0.4701、
  VERIFY 0.9857,与 weights61 存档 val_long 逐位对上。
- 判块档(loop_ab26 causal_base_pop32_g200 / loop_ab59 block_base):
  纯 causal 基线,D_IN=13(8 维块特征 + cols8-12 恒零),
  无 retrieval/relchunk/lt/差分,只有 relbias 因果注意力。
  与 ab_hub.hidden 不同构,自带 _hidden_block。
  复现验证: 三体裁 x 种子46/47 原 val_long score
  WIKI 0.5668/0.5618、BOOK 0.7512/0.7235、PAPER 0.9275/0.8801,
  与 results28 存档逐位对上;primary 0.7351 是这六个
  val_long score(1-MSE/var)均值,不是准确率。

权重来源:
- TOOLCALL/VERIFY: weights61_winner.npz, config=skill_fresh,
  seeds110-111,键 skill_fresh/<OP>/<seed>/{params/*,w,val_long}。
  注:注册表旧文案 "53.87弱" 是 skill_base 的 TOOLCALL score;
  实际接的 skill_fresh TOOLCALL val_long 均值 0.5092
  (0.4701/0.5483),tol_acc(|err|<0.05)原测 0.168,更弱,如实标。
  VERIFY val_long 0.9857/0.9685,tol_acc 原测 1.0。
- BLOCK_JUDGE: weights28_best.npz 里 causal_base_pop32_g200
  一组(其余 causal_base/pop32/pop64 是剂量对照,不是判块定版),
  体裁 WIKI/BOOK/PAPER 各一套基因组 x seeds46-47,
  键 causal_base_pop32_g200__<GENRE>__<seed>__<param>/readout。
  体裁必须由调用方给,三套基因组不互通、不平均。

任务单格式:
  TOOLCALL {"pairs":[[key,val],...],"query":key,"delta":d}
    key 在 0.1..0.9 网格不重复,2-6 对;val 在 [0,1];delta 在 [-0.3,0.3]。
    语义: 查表得 val,输出 clip(val+delta,0,1)(模型估,非代码算)。
  VERIFY {"values":[v,...],"claim":c}
    3-7 个值在 [0,1],claim 在 [0,1]。
    语义: 输出 0.5+(claim-mean(values))/2 的模型估计;
    0.5=claim 与均值一致,偏离方向/大小即 claim 误差一半。
  BLOCK_JUDGE {"genre":"WIKI|BOOK|PAPER","blocks":[[8维特征],...]}
    1-48 块,特征 [len,link,font,bold,punct,digit,depth,caps]
    (定义见 build_real_teacher2.features,约 0..1.2)。
    因果: 第 i 块判断只看第 0..i 块;逐块输出吸附到 {0,0.8,1}
    (0=杂块,0.8=标题/heading,1=正文;教师定义另有 0.4/0.6,
    嵌入教材里实际未出现,故合法集只取这三值)。
    只给单块也能跑,但脱离页面上下文不在原分布内,trust 更低。

用法:
  python3 hub_wire_b.py            # 新种子100题/档端到端实测
  from hub_wire_b import call_b, REGISTRY_PATCH
"""
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DM = 16

REGISTRY_PATCH = {
    "TOOLCALL": dict(
        tier="技能", config="skill_fresh",
        weights="weights61_winner.npz", seeds=(110, 111),
        domain="键0.1-0.9网格不重复2-6对,值[0,1],delta[-0.3,0.3],输出clip(查表值+delta)",
        reliable="弱:val_long score0.5092 tol05原测0.168;新种子100题(p6)tol05=0.25,"
                 "训练口径(p2-4)100题tol05=0.39;只当粗估,trust恒low",
        wired=True, why=None),
    "VERIFY": dict(
        tier="技能", config="skill_fresh",
        weights="weights61_winner.npz", seeds=(110, 111),
        domain="3-7个[0,1]值+claim[0,1],输出0.5+(claim-mean)/2估计",
        reliable="强:val_long score0.9771 tol05原测1.0;新种子100题(L7)tol05=1.00,"
                 "训练口径(L3-5)100题tol05=1.00;claim误差在训练集{0,±0.2,±0.35}外未测",
        wired=True, why=None),
    "BLOCK_JUDGE": dict(
        tier="判块webxtract", config="causal_base_pop32_g200",
        weights="weights28_best.npz", seeds=(46, 47),
        domain="genre=WIKI/BOOK/PAPER必填,1-48块x8维特征[len,link,font,bold,punct,digit,depth,caps],因果逐块判{0,0.8,1}",
        reliable="primary0.7351是val_long score均值非准确率;新种子100块tol0.1=0.73/吸附准确率0.77,"
                 "但BOOK/PAPER靠多数类(0.97/0.95),WIKI吸附16/34=多数类16/34,判块实际增益弱,trust恒low",
        wired=True, why=None),
}

_CACHE = {}


def _load(fname):
    if fname not in _CACHE:
        _CACHE[fname] = np.load(os.path.join(HERE, fname))
    return _CACHE[fname]


def _skill_genome(op, seed):
    z = _load("weights61_winner.npz")
    pre = f"skill_fresh/{op}/{seed}"
    p = {k[len(pre) + 8:]: z[k] for k in z.files
         if k.startswith(pre + "/params/")}
    return p, z[pre + "/w"]


def _block_genome(genre, seed):
    z = _load("weights28_best.npz")
    pre = f"causal_base_pop32_g200__{genre}__{seed}__"
    p = {k[len(pre):]: z[k].astype(float) for k in z.files
         if k.startswith(pre) and not k.endswith("readout")}
    return p, z[pre + "readout"].astype(float)


# ---------------- 前向(numpy,单基因组) ----------------
def _attn_softmax(a, mask):
    a = np.where(mask, -1e9, a)
    w = np.exp(a - a.max(-1, keepdims=True))
    return w / w.sum(-1, keepdims=True)


def _layers(p, E, extra_bias):
    """两层 causal 注意力+MLP;extra_bias(l,dist)->(T,T) 或 None。
    技能档在此之外另有 lt 缩放+差分注意力,见 _hidden_skill 内联版;
    本函数只供判块档(纯 relbias)。"""
    T = E.shape[1]
    dist = np.clip(np.arange(T)[:, None] - np.arange(T)[None, :], 0, 31)
    mask = np.triu(np.ones((T, T), bool), 1)
    for l in range(2):
        Q, K, V = E @ p[f"Wq{l}"].T, E @ p[f"Wk{l}"].T, E @ p[f"Wv{l}"].T
        a = Q @ K.transpose(0, 2, 1) / math.sqrt(DM) + p[f"relbias{l}"][dist][None]
        if extra_bias is not None:
            a = a + extra_bias(l)
        ctx = _attn_softmax(a, mask) @ V
        E = np.tanh(E + ctx @ p[f"Wo{l}"].T + p[f"b{l}"][None, None, :])
        H = np.tanh(E @ p[f"W1_{l}"].T + p[f"b1_{l}"][None, None, :])
        E = E + H @ p[f"W2_{l}"].T + p[f"b2_{l}"][None, None, :]
    return E


def _hidden_block(p, X):
    """判块: E=X@We.T 后纯 causal relbias 两层。X:(1,T,13)。"""
    return _layers(p, X @ p["We"].T, None)


def _hidden_skill(p, X):
    """技能: retrieval 内容读出 + relchunk + lt 缩放 + 差分注意力。
    与 loop_ab60_skill.Evaluator.hidden_seq(skill_fresh) 等价,
    亦与 ab_hub.hidden(content=('all',8),slot=False,lt_diff=True) 等价。
    X:(1,T,6)。"""
    B, T, _ = X.shape
    dist = np.clip(np.arange(T)[:, None] - np.arange(T)[None, :], 0, 31)
    mask = np.triu(np.ones((T, T), bool), 1)
    valid = np.arange(T)[None, :] <= np.arange(T)[:, None] - 2
    E = X @ p["We"].T
    Q, K, Vfull = E @ p["Wrq"].T, E @ p["Wrk"].T, E @ p["Wrv"].T
    V = np.zeros_like(E)
    V[:, :-1] = Vfull[:, 1:]  # 槽 s 读 s+1 的值
    scores = (Q @ K.transpose(0, 2, 1) / math.sqrt(DM)) \
        * math.exp(float(np.ravel(p["r_logtemp"])[0]))
    x0 = X[:, :, 0]
    bonus = -8.0 * (x0[:, :, None] - x0[:, None, :]) ** 2 \
        * X[:, :, 2][:, None, :]  # keyflag=ch2
    scores = scores + math.tanh(float(np.ravel(p["content_a"])[0])) * bonus
    scores = np.where(valid, scores, -1e9)
    att = np.exp(scores - scores.max(-1, keepdims=True))
    att = np.where(valid, att, 0)
    att /= np.maximum(att.sum(-1, keepdims=True), 1e-12)
    gate = ((X[:, :, 4] + X[:, :, 5]) > 0).astype(float)[:, :, None]
    E = E + float(np.ravel(p["r_alpha"])[0]) * gate * (att @ V)
    pos = np.arange(T)
    cd = np.clip(pos[:, None] // 4 - pos[None, :] // 4, 0, 7)
    wd = pos[:, None] % 4 - pos[None, :] % 4 + 3
    for l in range(2):
        Q, K, V = E @ p[f"Wq{l}"].T, E @ p[f"Wk{l}"].T, E @ p[f"Wv{l}"].T
        rel = p[f"relbias{l}"][dist] + p[f"relchunk{l}"][cd] \
            + p[f"relwithin{l}"][wd]
        lt = math.exp(float(np.ravel(p[f"lt_a{l}"])[0])
                      * math.log(max(T, 2) / 13.0))

        def attn(Q_, K_):
            a = (Q_ @ K_.transpose(0, 2, 1) / math.sqrt(DM) + rel[None]) * lt
            return _attn_softmax(a, mask)

        att_w = attn(Q, K)
        att2 = attn(E @ p[f"Wq2_{l}"].T, E @ p[f"Wk2_{l}"].T)
        lam = 1 / (1 + math.exp(-float(np.ravel(p[f"diff_lam{l}"])[0])))
        acoef = math.tanh(float(np.ravel(p[f"attn_a{l}"])[0]))
        ctx = ((1 - acoef) * att_w + acoef * (att_w - lam * att2)) @ V
        E = np.tanh(E + ctx @ p[f"Wo{l}"].T + p[f"b{l}"][None, None, :])
        H = np.tanh(E @ p[f"W1_{l}"].T + p[f"b1_{l}"][None, None, :])
        E = E + H @ p[f"W2_{l}"].T + p[f"b2_{l}"][None, None, :]
    return E


def _readout(H, w):
    A = np.concatenate([H, np.ones(H.shape[:2] + (1,))], axis=2)
    return A @ w


def _snap(raw, cands):
    c = np.asarray(cands, float)
    i = int(np.argmin(np.abs(c - raw)))
    return float(c[i]), float(abs(c[i] - raw))


# ---------------- 三档调用 ----------------
def _call_toolcall(task):
    try:
        pairs = [[float(k), float(v)] for k, v in task["pairs"]]
        query, delta = float(task["query"]), float(task["delta"])
    except (KeyError, TypeError, ValueError):
        return dict(ok=False, error="任务单须 {pairs:[[k,v]..],query,delta}")
    keys = [k for k, _ in pairs]
    if not (2 <= len(pairs) <= 6):
        return dict(ok=False, error="键值对数量超口径2-6(训练2-4,val_long6)")
    if any(abs(k * 10 - round(k * 10)) > 1e-9 or not (0.1 <= k <= 0.9)
           for k in keys + [query]):
        return dict(ok=False, error="键不在0.1..0.9网格")
    if len(set(keys)) != len(keys):
        return dict(ok=False, error="键重复")
    if query not in keys:
        return dict(ok=False, error="查询键不在表中")
    if any(not (0.0 <= v <= 1.0) for _, v in pairs):
        return dict(ok=False, error="值不在[0,1]")
    if not (-0.3 <= delta <= 0.3):
        return dict(ok=False, error="delta不在[-0.3,0.3]训练口径")
    p = len(pairs)
    X = np.zeros((1, 2 * p + 4, 6))
    for i, (k, v) in enumerate(pairs):
        X[0, 2 * i] = [2 * k - 1, 1, 1, 0, 0, 0]
        X[0, 2 * i + 1] = [2 * v - 1, 1, 0, 1, 0, 0]
    X[0, 2 * p] = [2 * query - 1, 0, 1, 0, 1, 0]
    X[0, 2 * p + 1] = [delta / 0.3, 1, 0, 1, 0, 0]
    X[0, 2 * p + 2, 5] = 1  # 中间位:检索值(诊断,不作答)
    X[0, 2 * p + 3, 5] = 1  # 末位:clip(val+delta)
    raws, retrieved = [], []
    for seed in (110, 111):
        params, w = _skill_genome("TOOLCALL", seed)
        out = _readout(_hidden_skill(params, X), w)[0]
        raws.append(float(out[-1]))
        retrieved.append(float(out[-2]))
    est = float(np.clip(np.mean(raws), 0.0, 1.0))  # 吸附合法集[0,1]
    return dict(ok=True, op="TOOLCALL", source="ab_genome",
                raw=[round(r, 4) for r in raws],
                retrieved_raw=[round(r, 4) for r in retrieved],
                estimate=round(est, 4), snapped=round(est, 4),
                snap_err=round(abs(est - float(np.mean(raws))), 4),
                seeds_agree=abs(raws[0] - raws[1]) < 0.1,
                verified=0.0 <= est <= 1.0,
                trust="low", reliability="low",
                note="verified仅范围性质非正确性;tol05实测p6=0.25/p2-4=0.39,只当粗估")


def _call_verify(task):
    try:
        vals = [float(v) for v in task["values"]]
        claim = float(task["claim"])
    except (KeyError, TypeError, ValueError):
        return dict(ok=False, error="任务单须 {values:[..],claim}")
    if not (3 <= len(vals) <= 7):
        return dict(ok=False, error="长度3-7之外拒绝(训练3-5,val_long7)")
    if any(not (0.0 <= v <= 1.0) for v in vals) or not (0.0 <= claim <= 1.0):
        return dict(ok=False, error="值/claim不在[0,1]")
    L = len(vals)
    X = np.zeros((1, L + 2, 6))
    X[0, :L, 0] = [2 * v - 1 for v in vals]
    X[0, :L, 1] = 1
    X[0, :L, 3] = 1
    X[0, L] = [2 * claim - 1, 0, 1, 0, 1, 0]
    X[0, L + 1, 5] = 1
    raws = []
    for seed in (110, 111):
        params, w = _skill_genome("VERIFY", seed)
        raws.append(float(_readout(_hidden_skill(params, X), w)[0, -1]))
    est = float(np.clip(np.mean(raws), 0.0, 1.0))
    # 训练 claim 误差集 {0,±0.2,±0.35} 对应合法集;实测吸附到此集
    # 反而略伤(claim 被 clip 到边界时真值不在集内),故只作附带字段,
    # 主估计用 clip 后的连续值。
    legal, lerr = _snap(est, [0.325, 0.4, 0.5, 0.6, 0.675])
    agree = abs(raws[0] - raws[1]) < 0.05
    return dict(ok=True, op="VERIFY", source="ab_genome",
                raw=[round(r, 4) for r in raws],
                estimate=round(est, 4), snapped=round(est, 4),
                legal_snapped=legal, legal_snap_err=round(lerr, 4),
                implied_claim_err=round(2 * (est - 0.5), 4),
                claim_consistent=abs(est - 0.5) < 0.05,
                seeds_agree=agree,
                verified=0.0 <= est <= 1.0,
                trust="ok" if agree else "low",
                reliability="ok" if agree else "low",
                note="estimate=0.5+(claim-mean)/2的模型估计;tol05新种子100题=1.00")


def _call_block(task):
    genre = task.get("genre")
    if genre not in ("WIKI", "BOOK", "PAPER"):
        return dict(ok=False,
                    error="genre必填且须WIKI/BOOK/PAPER(三套基因组不互通)")
    try:
        blocks = np.asarray(task["blocks"], float)
    except (KeyError, TypeError, ValueError):
        return dict(ok=False, error="任务单须 {genre,blocks:[[8维]..]}")
    if blocks.ndim != 2 or blocks.shape[1] != 8 \
            or not (1 <= len(blocks) <= 48):
        return dict(ok=False, error="blocks须1-48块x8维特征(训练T32/val_longT48)")
    if not np.isfinite(blocks).all() \
            or (blocks < -0.2).any() or (blocks > 1.5).any():
        return dict(ok=False, error="特征须有限且约在[0,1.2](len维上限1.2)")
    X = np.zeros((1, len(blocks), 13))
    X[0, :, :8] = blocks  # cols8-12 恒零,与 causal_base 训练一致
    outs = []
    for seed in (46, 47):
        params, w = _block_genome(genre, seed)
        outs.append(_readout(_hidden_block(params, X), w)[0])
    raw_mean = np.mean(outs, axis=0)
    snapped, errs, agree = [], [], []
    for i in range(len(blocks)):
        s, e = _snap(float(raw_mean[i]), [0.0, 0.8, 1.0])
        snapped.append(s)
        errs.append(round(e, 4))
        agree.append(_snap(float(outs[0][i]), [0.0, 0.8, 1.0])[0]
                     == _snap(float(outs[1][i]), [0.0, 0.8, 1.0])[0])
    return dict(ok=True, op="BLOCK_JUDGE", source="ab_genome", genre=genre,
                raw=[[round(float(x), 4) for x in o] for o in outs],
                estimate=[round(float(x), 4) for x in raw_mean],
                snapped=snapped, snap_err=errs, seeds_agree=agree,
                verified=all(s in (0.0, 0.8, 1.0) for s in snapped),
                trust="low", reliability="low",
                note="0=杂块/0.8=标题/1=正文;verified仅合法集性质;"
                     "WIKI吸附准确率≈多数类,BOOK/PAPER靠多数类,增益弱")


def call_b(op, task):
    """子任务B三档入口。未知 op 明确拒绝,不冒充。"""
    if op == "TOOLCALL":
        return _call_toolcall(task)
    if op == "VERIFY":
        return _call_verify(task)
    if op == "BLOCK_JUDGE":
        return _call_block(task)
    return dict(ok=False, error=f"hub_wire_b只接TOOLCALL/VERIFY/BLOCK_JUDGE,不接{op}")


# ---------------- 新种子100题端到端实测 ----------------
def _test_skill():
    """原分布采样(loop_ab60 make_skill/make_skill_mixed 同口径),
    新种子 20261225(训练110-111/val split均未用)。
    exact 口径 = 原 tol_acc: |estimate-真值|<0.05(输出连续,无网格真值)。
    主测 val_long 口径(TOOLCALL p6 / VERIFY L7)100题,
    附训练口径(TOOLCALL p2-4 / VERIFY L3-5)100题标可靠范围。
    真值由本采样器算(checker),call_b 不接触。"""
    for op in ("TOOLCALL", "VERIFY"):
        for label in ("val_long", "train_mixed"):
            rng = np.random.default_rng(20261225)
            hits = mae = 0.0
            per_seed = [0, 0]
            ys, es = [], []
            for _ in range(100):
                if op == "TOOLCALL":
                    p = 6 if label == "val_long" else int(rng.integers(2, 5))
                    keys = rng.choice(np.arange(0.1, 1.0, 0.1), p,
                                      replace=False)
                    vals = rng.uniform(0, 1, p)
                    qi = int(rng.integers(0, p))
                    delta = float(rng.uniform(-0.3, 0.3))
                    task = dict(pairs=[[float(k), float(v)]
                                       for k, v in zip(keys, vals)],
                                query=float(keys[qi]), delta=delta)
                    y = float(np.clip(vals[qi] + delta, 0, 1))
                else:
                    L = 7 if label == "val_long" else int(rng.integers(3, 6))
                    vals = rng.uniform(0, 1, L)
                    err = float(rng.choice([0.0, 0.0, 0.2, -0.2, 0.35, -0.35]))
                    claim = float(np.clip(vals.mean() + err, 0, 1))
                    task = dict(values=[float(v) for v in vals], claim=claim)
                    y = 0.5 + (claim - vals.mean()) / 2
                r = call_b(op, task)
                assert r["ok"], r
                e = r["estimate"]
                ys.append(y)
                es.append(e)
                hits += abs(e - y) < 0.05
                mae += abs(e - y)
                for i in range(2):
                    per_seed[i] += abs(np.clip(r["raw"][i], 0, 1) - y) < 0.05
            ys, es = np.array(ys), np.array(es)
            score = 1 - ((es - ys) ** 2).mean() / ys.var()
            print(f"{op} {label} 新种子100题: tol05(exact口径)={hits:.0f}/100 "
                  f"MAE={mae/100:.4f} score={score:.4f} "
                  f"单种子tol05={per_seed[0]}/100,{per_seed[1]}/100")


def _test_block():
    """原分布: eval pool(每体裁18页中 idx%3==2 的6页留出页)重采样
    + 特征噪声0.02,val_long T48 口径位置均匀;新种子20261225。
    100块按体裁 34/33/33,每块带页面前缀上下文走 call_b,取末块判断。
    exact 口径双报: 原 tol_acc |raw-标签|<0.1 与吸附{0,0.8,1}准确率。
    局限: 留出页只有6页/体裁,新种子只换采样与噪声,不是新页面;
    BOOK/PAPER 标签高度偏斜,须对照多数类基线看。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "loop_ab59_block", os.path.join(HERE, "loop_ab59_block.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rng = np.random.default_rng(20261225)
    tot_tol = tot_acc = tot_n = 0
    for genre, n in (("WIKI", 34), ("BOOK", 33), ("PAPER", 33)):
        pool = [pg for i, pg in enumerate(mod._PAGES[genre]) if i % 3 == 2]
        tol = acc = 0
        labels = []
        for _ in range(n):
            blocks = np.array(pool[rng.integers(len(pool))]["blocks"], float)
            pos = int(rng.integers(min(len(blocks), 48)))
            feats = blocks[:pos + 1, :8] + rng.normal(0, 0.02, (pos + 1, 8))
            r = call_b("BLOCK_JUDGE",
                       dict(genre=genre, blocks=feats.tolist()))
            assert r["ok"], r
            y = float(blocks[pos, 12])
            labels.append(y)
            tol += abs(r["estimate"][-1] - y) < 0.1
            acc += r["snapped"][-1] == y
        maj = max(labels.count(v) for v in (0.0, 0.8, 1.0))
        print(f"BLOCK_JUDGE {genre} 新种子{n}块: tol0.1={tol}/{n} "
              f"吸附准确率={acc}/{n} 多数类基线={maj}/{n} "
              f"标签分布0/0.8/1={labels.count(0.0)}/{labels.count(0.8)}/"
              f"{labels.count(1.0)}")
        tot_tol += tol
        tot_acc += acc
        tot_n += n
    print(f"BLOCK_JUDGE 合计{tot_n}块: tol0.1={tot_tol}/{tot_n} "
          f"吸附准确率={tot_acc}/{tot_n}")


if __name__ == "__main__":
    _test_skill()
    _test_block()
    # 接口冒烟:拒绝路径
    print(call_b("TOOLCALL", dict(pairs=[[0.1, 0.5]], query=0.1, delta=0.0)))
    print(call_b("BLOCK_JUDGE", dict(blocks=[[0.5] * 8])))
    print(call_b("COPY", {}))
