#!/usr/bin/env python3
"""AB 中枢接线子任务A: 符号基因组 SYM_COPY + 世界三档 OCCLUDE/INTERVENE/PLAN。

独立模块, 不改 ab_hub.py。主 agent 集成时把 REGISTRY_PATCH 并入
ab_hub.REGISTRY, 并在 call() 里把这几个 op 路由到 call_a(op, task)。

口径 (照 ab80 ZH_MEASURE 先例): 真基因组前向出结果, 查表/性质检查只作
verified 验算门, 验算不过只标记并建议回退, 不偷偷用代码算正确答案冒充。
trust 看多种子一致 + snap_err, 不冒充可靠。

符号 SYM_COPY/CASE/NEXT/TONE_STRIP:
  权重 genomes91_tonemap{178,179,180,181}.jsonl (ab90 tonemap 基线,
  四种子 mean 0.9790 / SYM_COPY 0.9541 / CASE_UP 1.000 / CASE_LOW 1.000 /
  TONE 0.9805 / NEXT 0.9605, val_long len7 教师强制口径; 2026-12-25 由
  ab89 shiftgate 换入)。tonemap 前向 = shiftgate 全部 + 指针分布过
  TONE_STRIP 确定性 many-to-one 映射矩阵 (25声调源->6元音目标) 乘
  标量门 tone_g (进化值1.29-1.70) 乘 (1-prev_feat) 复制持续关。
  基因组文件只存身体参数, 读出头 w 是零占位: 进化时每代用岭回归
  (train 512 题 len3-5, lambda=10, 每任务单独拟合) 现拟合读出头。
  本模块加载时按同一程序对每种子重拟合五任务读出头 (确定性,
  只用任务生成分布, 不用查询答案); 移植前向已逐位复现四种子五任务
  存档 val_long 分数 (20 个数全等)。
  推理是自回归: 输出位逐个喂自己的预测 (训练/评测是教师强制,
  中枢没有答案可喂)。四种子各跑一遍, 逐位多数票, 同票用四种子
  logits 和破同分。ptr_w/ptr_b/tied_a/Wptr/cue_off/tone_grp 在
  tonemap 前向里不用 (死参数)。
  CASE 只收纯大小写串 (混合 prev_cat 模式锁定实测整串1/100 拒绝);
  TONE_STRIP 只收带调字母串3-7 (训练源全声调符号, 非声调拒绝分段)。
  自回归实测 (新种子20261225, len7 100题): COPY 逐位0.9171/整串66
  (shiftgate 0.9629/76, COPY 教师强制 -0.0225 在自回归放大),
  首字母第一位仍 0/24、纯字母逐位0/700; CASE 纯小写/纯大写整串均100;
  NEXT 逐位0.8586/整串78; TONE 逐位0.9729/整串82 (查表时代无此数)。

世界三档:
  权重 weights68_winner.npz, config slot_walk_pop32_g800, 种子124-125,
  编码/任务生成移植自 loop_ab66_world2.py / loop_ab67_world_recheck.py。
  前向与 ab_hub.hidden 不同: 无检索/slot 通道、无 relchunk, 只有
  We + 两层 relbias 注意力; slot_walk 只在输入编码里 (遮挡位 ch3=1
  且 ch0 填中枢按可见段外推的位置, OCCLUDE 的功劳要打折, 同
  MATH_PARITY 的 ch2)。ln* 参数在前向里不用 (死参数)。
  移植前向已逐位复现六个存档 val_long 分数。输出连续值在 [0,1],
  吸附 = clip 到合法值集 [0,1] (PLAN 动作 clip 到 [-0.95,0.95]);
  exact 按原 tol_acc 口径 |err|<0.05 (逐位 + 整题), 不是网格 exact。
  三档 exact 都弱 (见 reliable), 接通不等于可靠, trust 最高只给 medium。

用法:
  python3 hub_wire_a.py            # 100 题端到端实测 (新种子 20261225)
  from hub_wire_a import call_a, REGISTRY_PATCH
  call_a("SYM_COPY", {"text": "a+b=√πx"})
  call_a("OCCLUDE", {"positions": [0.2,0.3,0.4,0.5,0.6,0.7,0.8],
                     "occluded": 4, "predict": 5})
  call_a("INTERVENE", {"x0": 0.1, "actions": [0.5,-0.2,0.3,0.0,0.9]})
  call_a("PLAN", {"start": 0.2, "target": 0.8,
                  "winds": [0.01,-0.02,0.0,0.03,-0.01,0.02,0.0]})
"""
import base64
import json
import math
import os
import sys
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from ab_symbols import (BOS, PAD, SYMBOLS, TONE_STRIP, VOCAB, VOCAB_ALL,
                        _ids_of, decode, encode)

DM = 16

REGISTRY_PATCH = {
    "SYM_COPY": dict(
        tier="基础符号档tonemap(ab90基线)", config="tonemap",
        weights="genomes91_tonemap{178,179,180,181}.jsonl",
        seeds=(178, 179, 180, 181),
        domain="233清单内文本,符号数3-7(训练len3-5/val_long len7),空格不在清单拒绝",
        reliable=("真基因组自回归四种子多数票;AB val_long COPY0.9541(shiftgate0.9766);"
                  "新种子100题len7逐位exact0.9171整串66/100(shiftgate 0.9629/76,自回归降幅放大),"
                  "len3-6整串59-71;首符号英文字母第一位仍系统性错(0/24),纯字母串逐位0/700整串0/100"
                  "(模式锁定整体偏移,如hello->ifmmp),verified=查表往返把关不过回退查表;"
                  "读出头加载时按训练口径岭重拟合(未存档)"),
        wired=True, kind="ab_genome"),
    "SYM_CASE": dict(
        tier="基础符号档tonemap(ab90基线)", config="tonemap",
        weights="genomes91_tonemap{178,179,180,181}.jsonl",
        seeds=(178, 179, 180, 181),
        domain="纯小写或纯大写字母串3-7大小写互转,混合大小写/非字母拒绝(训练分布外,实测混合整串1/100)",
        reliable=("真基因组自回归四种子多数票;AB val_long CASE_UP/LOW均1.000;"
                  "新种子100题len7纯小写/纯大写整串均100/100;混合大小写逐位0.5129整串1/100拒绝;"
                  "verified=查表swapcase把关不过回退"),
        wired=True, kind="ab_genome"),
    "SYM_TONE_STRIP": dict(
        tier="基础符号档tonemap(ab90基线)", config="tonemap",
        weights="genomes91_tonemap{178,179,180,181}.jsonl",
        seeds=(178, 179, 180, 181),
        domain="带调拼音字母串3-7去声调(训练源全是声调符号),非声调符号/空格拒绝请分段",
        reliable=("真基因组自回归四种子多数票(指针分布过声调映射矩阵+tone_g门+复制持续关);"
                  "AB val_long TONE0.9805(shiftgate0.623查表);新种子100题len7逐位0.9729整串82/100,"
                  "len3-6整串87-97;verified=查表去声调把关不过回退"),
        wired=True, kind="ab_genome"),
    "SYM_NEXT": dict(
        tier="基础符号档tonemap(ab90基线)", config="tonemap",
        weights="genomes91_tonemap{178,179,180,181}.jsonl",
        seeds=(178, 179, 180, 181),
        domain="小写字母串3-7下一位,z->a",
        reliable=("真基因组自回归四种子多数票;AB val_long NEXT0.9605;"
                  "新种子100题len7逐位0.8586整串78/100(shiftgate 0.8471/73);"
                  "z回绕位仍易错(xyz->yzA);verified=查表下一位把关不过回退"),
        wired=True, kind="ab_genome"),
    "OCCLUDE": dict(
        tier="世界④slot_walk", config="slot_walk_pop32_g800",
        weights="weights68_winner.npz", seeds=(124, 125),
        domain="可见位置[0,1]长3-7,遮挡1-4步,预测1-5步(val_long口径7/4/5)",
        reliable=("已接线但弱:新种子100题val_long口径逐位tol@0.05为0.2500、整题0/100,"
                  "MAE0.1186;不如编码通道自带外推(逐位约0.73),勿采信,trust最高medium;"
                  "遮挡位ch0是中枢外推填的,功劳打折"),
        wired=True, kind="ab_genome"),
    "INTERVENE": dict(
        tier="世界④slot_walk", config="slot_walk_pop32_g800",
        weights="weights68_winner.npz", seeds=(124, 125),
        domain="x0在[-0.5,0.5],动作序列长3-9每步[-1,1](val_long口径长9)",
        reliable=("已接线:新种子100题长9 tol@0.05为47/100,MAE0.0992;"
                  "短序列长5约0.61/长3约0.75;双种子一致只弱分离对错,trust最高medium"),
        wired=True, kind="ab_genome"),
    "PLAN": dict(
        tier="世界④slot_walk", config="slot_walk_pop32_g800",
        weights="weights68_winner.npz", seeds=(124, 125),
        domain="start/target在[0.1,0.9],winds长3-7每步[-0.08,0.08](val_long口径长7)",
        reliable=("已接线:新种子100题长7逐位tol@0.05为0.6157、整题1/100,MAE0.0451;"
                  "动作代回动力学仿真verified门通过91/100,trust最高medium"),
        wired=True, kind="ab_genome"),
}

# ---------------- 符号基因组 (tonemap) ----------------
# 源符号类别: 0 lower / 1 upper / 2 tone / 3 other (同 loop_ab87)
_CAT = np.full(VOCAB_ALL, 3, dtype=int)
for _i in _ids_of("letter_lower"):
    _CAT[_i] = 0
for _i in _ids_of("letter_upper"):
    _CAT[_i] = 1
for _i in TONE_STRIP:
    _CAT[_i] = 2

_SYM_SEEDS = (178, 179, 180, 181)
_OFFSETS = (-164, -163, -162, -161, -26, -1, 0, 1, 26)
_WMASK = np.zeros((4, 5, len(_OFFSETS)))
_WMASK[:2, :, 4:] = 1  # shiftgate: 只许 lower/upper 源行的字母偏移
_SYM_TASKS = ("SYM_COPY", "SYM_CASE_UP", "SYM_CASE_LOW",
              "SYM_TONE_STRIP", "SYM_NEXT")
# tonemap 声调映射矩阵 M[src,dst]=1 iff dst=TONE_STRIP[src] (同 loop_ab90)
_TONE_MAP = np.zeros((VOCAB, VOCAB))
for _s, _d in TONE_STRIP.items():
    _TONE_MAP[_s, _d] = 1.0
_SYM_CACHE = None


def _scalar(a):
    return float(np.ravel(a)[0])


def _sym_hidden(p, X):
    """X (B,T) 符号ID -> (B,T,DM)。移植 loop_ab90 Pop.hidden (tonemap)。"""
    B, T = X.shape
    pos = np.arange(T)
    dist = np.clip(pos[:, None] - pos[None, :], 0, 31)
    mask = np.triu(np.ones((T, T), bool), 1)
    cd = np.clip(pos[:, None] // 4 - pos[None, :] // 4, 0, 7)
    wd = pos[:, None] % 4 - pos[None, :] % 4 + 3
    E = p["emb"][X]
    # 序数 slot 通道: 第k输出读第k源, 分数 -4*dord^2
    Lpos = (X == BOS).argmax(1)
    out_ord = pos[None, :] - Lpos[:, None]
    dord = out_ord[:, :, None] - pos[None, None, :]
    s = -4.0 * dord.astype(float) ** 2
    val = pos[None, None, :] < Lpos[:, None, None]
    s = np.where(val, s, -1e9)
    a = np.exp(s - s.max(-1, keepdims=True))
    a = np.where(val, a, 0)
    a /= np.maximum(a.sum(-1, keepdims=True), 1e-12)
    read = a @ (E @ p["Wslot"].T)
    gate = (out_ord >= 0).astype(float)[:, :, None]
    E = E + math.tanh(_scalar(p["slot_a"])) * gate * read
    for l in range(2):
        Q, K, V = E @ p[f"Wq{l}"].T, E @ p[f"Wk{l}"].T, E @ p[f"Wv{l}"].T
        att = (Q @ K.transpose(0, 2, 1) / math.sqrt(DM)
               + p[f"relbias{l}"][dist][None]
               + p[f"relchunk{l}"][cd][None]
               + p[f"relwithin{l}"][wd][None])
        att = np.where(mask, -1e9, att)
        w = np.exp(att - att.max(-1, keepdims=True))
        w /= w.sum(-1, keepdims=True)
        E = np.tanh(E + (w @ V) @ p[f"Wo{l}"].T + p[f"b{l}"][None, None, :])
        H = np.tanh(E @ p[f"W1_{l}"].T + p[f"b1_{l}"][None, None, :])
        E = E + H @ p[f"W2_{l}"].T + p[f"b2_{l}"][None, None, :]
    return E


def _sym_logits(p, W, X):
    """岭读出 + 指针门 + shiftgate 偏移混合 + tonemap 声调映射 (均复制持续关)。"""
    B, T = X.shape
    pos = np.arange(T)
    H = _sym_hidden(p, X)
    A = np.concatenate([H, np.ones((B, T, 1))], axis=2)
    pred = A @ W
    Lpos = (X == BOS).argmax(1)
    out_ord = pos[None, :] - Lpos[:, None]
    dord = out_ord[:, :, None] - pos[None, None, :]
    s = -4.0 * dord.astype(float) ** 2
    val = pos[None, None, :] < Lpos[:, None, None]
    s = np.where(val, s, -1e9)
    a = np.exp(s - s.max(-1, keepdims=True))
    a = np.where(val, a, 0)
    a /= np.maximum(a.sum(-1, keepdims=True), 1e-12)
    dist = np.zeros((B, T, VOCAB))
    src = np.clip(X, 0, VOCAB - 1)
    for j in range(T):
        dist[np.arange(B)[:, None], pos[None, :], src[:, j][:, None]] += a[:, :, j]
    cat_oh = np.zeros((B, T, 4))
    cat_oh[np.arange(B)[:, None], pos[None, :], _CAT[X]] = 1.0
    cat_feat = a @ cat_oh
    k = out_ord
    src_prev = np.take_along_axis(X, np.clip(k - 1, 0, None), axis=1)
    prev = ((k >= 1) & (k < Lpos[:, None]) & (X == src_prev)).astype(float)
    coeff = (_scalar(p["ptr_g"]) + cat_feat @ p["ptr_cat"]
             + _scalar(p["ptr_prev"]) * prev)
    pred = pred + coeff[:, :, None] * dist
    # shiftgate 偏移混合: eff[源类别,上一输出类别,偏移], 复制持续时关
    prev_cat = np.where((k >= 1) & (k < Lpos[:, None]), _CAT[X], 4)
    prevoh = np.zeros((B, T, 5))
    prevoh[np.arange(B)[:, None], pos[None, :], prev_cat] = 1.0
    eff = np.einsum("btc,btq,cqo->bto", cat_feat, prevoh,
                    p["shift_w"] * _WMASK)
    eff = eff * (1.0 - prev)[:, :, None]
    shifted = np.stack([np.roll(dist, o, axis=2) for o in _OFFSETS], axis=2)
    pred = pred + np.einsum("bto,btov->btv", eff, shifted)
    # tonemap: 指针分布过声调映射矩阵, 标量门 tone_g, 复制持续时关
    mapped = dist @ _TONE_MAP
    return pred + _scalar(p["tone_g"]) * (1.0 - prev)[:, :, None] * mapped


def _sym_genomes():
    """加载四种子身体参数 + 按训练口径重拟合四任务岭读出头 (缓存)。
    返回 [(seed, params, {task: W})]。"""
    global _SYM_CACHE
    if _SYM_CACHE is not None:
        return _SYM_CACHE
    from ab_symbols import TASKS, make_task
    out = []
    for seed in _SYM_SEEDS:
        path = os.path.join(HERE, f"genomes91_tonemap{seed}.jsonl")
        with open(path) as f:
            g = json.loads(f.readline()[len("GENOME_JSON "):])
        assert g["config"] == "tonemap" and g["seed"] == seed, path
        p = {}
        for k, v in g["params"].items():
            p[k] = np.frombuffer(
                zlib.decompress(base64.b64decode(v["b64"])),
                dtype=np.float64).reshape(v["shape"])
        # 读出头重拟合: 与 loop_ab89 evaluate 同程序
        # (train split rng 71000+1000*seed+100*TASKS.index(task), 512题len3-5)
        heads = {}
        for task in _SYM_TASKS:
            rng = np.random.default_rng(
                71000 + 1000 * seed + 100 * TASKS.index(task))
            Xtr, Ytr, Mtr = make_task(task, rng, 512, (3, 4, 5))
            H = _sym_hidden(p, Xtr)
            B, T, dm = H.shape
            A = np.concatenate([H, np.ones((B, T, 1))],
                               axis=2).reshape(B * T, dm + 1)
            Yoh = np.zeros(Ytr.shape + (VOCAB,))
            np.put_along_axis(Yoh, np.clip(Ytr, 0, VOCAB - 1)[:, :, None],
                              1.0, axis=2)
            Yt = (Yoh * Mtr[:, :, None]).reshape(B * T, VOCAB)
            Aw = A * Mtr.reshape(-1)[:, None]
            heads[task] = np.linalg.solve(
                Aw.T @ A + 10.0 * np.eye(dm + 1), Aw.T @ Yt)
        out.append((seed, p, heads))
    _SYM_CACHE = out
    return out


def _sym_copy_batch(src, tasks=None):
    """src (B,L) ID -> (out (B,L), per_seed (4,B,L), vote_margin (B,L))。
    tasks: 每位任务名列表 (默认全 SYM_COPY; SYM_CASE 混合大小写逐位选头)。
    每种子自回归喂自己的预测; 逐位多数票, 同票用 logits 和破同分。"""
    src = np.asarray(src, dtype=int)
    B, L = src.shape
    if tasks is None:
        tasks = ["SYM_COPY"] * L
    per_seed, per_logits = [], []
    for _seed, p, heads in _sym_genomes():
        X = np.full((B, 16), PAD)
        X[:, :L] = src
        X[:, L] = BOS
        out = np.zeros((B, L), dtype=int)
        logits = np.zeros((B, L, VOCAB))
        for k in range(L):
            lg = _sym_logits(p, heads[tasks[k]], X)[:, L + k, :]
            logits[:, k, :] = lg
            pred = lg.argmax(-1)
            out[:, k] = pred
            if k + 1 < L:
                X[:, L + 1 + k] = pred
        per_seed.append(out)
        per_logits.append(logits)
    per_seed = np.stack(per_seed)            # 4,B,L
    logit_sum = np.stack(per_logits).sum(0)  # B,L,VOCAB
    votes = np.zeros((B, L, VOCAB))
    for i in range(len(_SYM_SEEDS)):
        np.add.at(votes, (np.arange(B)[:, None], np.arange(L)[None, :],
                          per_seed[i]), 1.0)
    # 先比票数再比 logits 和: 票数乘大常数叠加 (logits 量级 << 100)
    out = (votes * 100.0 + logit_sum).argmax(-1)
    margin = np.sort(votes, axis=2)[:, :, -1] - np.sort(votes, axis=2)[:, :, -2]
    return out, per_seed, margin


def _call_sym_copy(task):
    text = task.get("text")
    if not isinstance(text, str) or not text:
        return dict(ok=False, error="SYM_COPY 需要 text 字符串")
    if " " in text:
        return dict(ok=False, error="空格不在233清单,基因组没见过,拒绝(请分段调用)")
    try:
        ids = encode(text)
    except ValueError as e:
        return dict(ok=False, error=str(e))
    if not (3 <= len(ids) <= 7):
        return dict(ok=False,
                    error=f"符号数{len(ids)}超口径3-7(训练len3-5/val_long len7),拒绝")
    out, per_seed, margin = _sym_copy_batch(np.array([ids]))
    out_ids = out[0].tolist()
    agree = bool((per_seed[:, 0, :] == out_ids).all())
    verified = out_ids == ids  # 查表往返验算门, 只标记不改结果
    note = "真基因组自回归四种子多数票;读出头加载时按训练口径岭重拟合"
    return dict(ok=True, op="SYM_COPY", source="ab_genome_tonemap",
                text=decode(out_ids), ids=out_ids, input_ids=ids,
                per_seed_texts=[decode(per_seed[i, 0].tolist())
                                for i in range(len(_SYM_SEEDS))],
                seeds_agree=agree,
                vote_margin_min=int(margin[0].min()),
                verified=verified,
                trust="ok" if verified and agree else
                      ("medium" if verified else "low"),
                reliability="ok" if verified else "low",
                note=note,
                **({} if verified else
                   {"recommendation": "验算门未过(输出与输入不一致),回退查表SYM映射,勿采信基因组输出"}))


def _call_sym_genome_task(op, task):
    """SYM_CASE/SYM_NEXT/SYM_TONE_STRIP: tonemap 真基因组, 查表只作验算门。"""
    text = task.get("text")
    if not isinstance(text, str) or not text:
        return dict(ok=False, error=f"{op} 需要 text 字符串")
    if " " in text:
        return dict(ok=False, error="空格不在233清单,基因组没见过,拒绝(请分段调用)")
    try:
        ids = encode(text)
    except ValueError as e:
        return dict(ok=False, error=str(e))
    if not (3 <= len(ids) <= 7):
        return dict(ok=False,
                    error=f"符号数{len(ids)}超口径3-7(训练len3-5/val_long len7),拒绝")
    lower, upper = _ids_of("letter_lower"), _ids_of("letter_upper")
    if op == "SYM_TONE_STRIP":
        if any(i not in TONE_STRIP for i in ids):
            return dict(ok=False, error="SYM_TONE_STRIP 基因组口径只收带调拼音字母串(训练源全是声调符号),非声调符号拒绝,请分段调用")
        tasks = ["SYM_TONE_STRIP"] * len(ids)
        expect = [TONE_STRIP[i] for i in ids]
    elif op == "SYM_NEXT":
        if any(i not in lower for i in ids):
            return dict(ok=False, error="SYM_NEXT 只收小写字母 a-z")
        tasks = ["SYM_NEXT"] * len(ids)
        expect = [lower[(lower.index(i) + 1) % 26] for i in ids]
    else:  # SYM_CASE
        if any(i not in lower and i not in upper for i in ids):
            return dict(ok=False, error="SYM_CASE 基因组口径只收英文字母串,非字母拒绝")
        if any(i in lower for i in ids) and any(i in upper for i in ids):
            return dict(ok=False, error="SYM_CASE 混合大小写在训练分布外(实测整串3/100),拒绝,请分纯大小写段调用")
        tasks = ["SYM_CASE_UP" if i in lower else "SYM_CASE_LOW" for i in ids]
        expect = [upper[lower.index(i)] if i in lower
                  else lower[upper.index(i)] for i in ids]
    out, per_seed, margin = _sym_copy_batch(np.array([ids]), tasks)
    out_ids = out[0].tolist()
    agree = bool((per_seed[:, 0, :] == out_ids).all())
    verified = out_ids == expect
    return dict(ok=True, op=op, source="ab_genome_tonemap",
                text=decode(out_ids), ids=out_ids, input_ids=ids,
                per_seed_texts=[decode(per_seed[i, 0].tolist())
                                for i in range(len(_SYM_SEEDS))],
                seeds_agree=agree, vote_margin_min=int(margin[0].min()),
                verified=verified,
                trust="ok" if verified and agree else
                      ("medium" if verified else "low"),
                reliability="ok" if verified else "low",
                note="真基因组自回归四种子多数票;查表只作验算门",
                **({} if verified else
                   {"recommendation": "验算门未过,回退查表SYM映射,勿采信基因组输出"}))


def _call_sym_map(op, task):
    """TONE_STRIP: AB 分数未过门槛, 查表, 标注非 AB 认得。"""
    text = task.get("text")
    if not isinstance(text, str) or not text:
        return dict(ok=False, error=f"{op} 需要 text 字符串")
    try:
        parts = []
        for seg in text.split(" "):
            ids = encode(seg) if seg else []
            parts.append(decode([TONE_STRIP.get(j, j) for j in ids]))
        ab = "TONE_STRIP shiftgate均分0.623"
        return dict(ok=True, op=op, source="hub_mapping",
                    text=" ".join(parts), verified=True,
                    note=f"查表,非AB认得(AB {ab}未过门槛)")
    except ValueError as e:
        return dict(ok=False, error=str(e))

# ---------------- 世界三档 (slot_walk) ----------------
_WORLD_CACHE = None


def _world_genomes(op):
    global _WORLD_CACHE
    if _WORLD_CACHE is None:
        _WORLD_CACHE = np.load(os.path.join(HERE, "weights68_winner.npz"))
    z = _WORLD_CACHE
    out = []
    for seed in (124, 125):
        pre = f"slot_walk_pop32_g800/{op}/{seed}"
        p = {k[len(pre) + 8:]: z[k] for k in z.files
             if k.startswith(pre + "/params/")}
        out.append((seed, p, z[pre + "/w"]))
    return out


def _world_hidden(p, X):
    """X (B,T,6) -> (B,T,16)。移植 loop_ab66 Evaluator.hidden_seq:
    无检索/slot 通道, 两层 relbias 注意力, ln 参数不用。"""
    B, T, _ = X.shape
    pos = np.arange(T)
    dist = np.clip(pos[:, None] - pos[None, :], 0, 31)
    mask = np.triu(np.ones((T, T), bool), 1)
    E = X @ p["We"].T
    for l in range(2):
        Q, K, V = E @ p[f"Wq{l}"].T, E @ p[f"Wk{l}"].T, E @ p[f"Wv{l}"].T
        att = Q @ K.transpose(0, 2, 1) / math.sqrt(DM) + p[f"relbias{l}"][dist][None]
        att = np.where(mask, -1e9, att)
        w = np.exp(att - att.max(-1, keepdims=True))
        w /= w.sum(-1, keepdims=True)
        E = np.tanh(E + (w @ V) @ p[f"Wo{l}"].T + p[f"b{l}"][None, None, :])
        H = np.tanh(E @ p[f"W1_{l}"].T + p[f"b1_{l}"][None, None, :])
        E = E + H @ p[f"W2_{l}"].T + p[f"b2_{l}"][None, None, :]
    return E


def _world_raws(op, X):
    """双种子原始输出列表, 每项 (B,T)。"""
    outs = []
    for _seed, p, w in _world_genomes(op):
        H = _world_hidden(p, X)
        A = np.concatenate([H, np.ones(H.shape[:2] + (1,))], axis=2)
        outs.append(A @ w)
    return outs


def _apply_slot_walk(X):
    """移植 loop_ab66 apply_slot_walk: 遮挡空白位 ch3=1, ch0 填按可见段
    外推的位置 (只用可见 token, 反射折回 [-1,1])。这是中枢编码,
    不是基因组算的, OCCLUDE 功劳打折的原因。"""
    X = X.copy()
    for i in range(X.shape[0]):
        q = np.nonzero(X[i, :, 5] > 0)[0]
        end = int(q[0]) if len(q) else X.shape[1]
        blank = np.abs(X[i, :end]).sum(axis=1) == 0
        if not blank.any():
            continue
        vis = np.nonzero((X[i, :end, 1] > 0) & (X[i, :end, 3] > 0))[0]
        X[i, :end, 3] = np.where(blank, 1.0, X[i, :end, 3])
        if len(vis) < 2:
            continue
        t1 = int(vis[-1])
        p1 = X[i, t1, 0]
        diffs = np.diff(X[i, vis, 0]) / np.maximum(1, np.diff(vis))
        speed = float(np.abs(diffs).max())
        if abs(diffs[-1]) >= 0.99 * speed:
            vel = float(diffs[-1])
        elif len(diffs) >= 2:
            vel = -float(np.sign(diffs[-2])) * speed
        else:
            vel = -float(np.sign(diffs[-1])) * speed
        for t in np.nonzero(blank)[0]:
            if t <= t1:
                continue
            p = p1 + vel * (t - t1)
            p = (p + 1.0) % 4.0
            if p > 2.0:
                p = 4.0 - p
            X[i, t, 0] = p - 1.0
    return X


def _world_result(op, X, out_pos, lo, hi, extra):
    """双种子平均 -> 吸附 clip[lo,hi] -> trust/verified 骨架。
    out_pos: 输出位下标列表; extra(dict) 由各档补 verified/note 等。"""
    raws = _world_raws(op, X)
    r0 = raws[0][0, out_pos]
    r1 = raws[1][0, out_pos]
    mean = (r0 + r1) / 2
    snapped = np.clip(mean, lo, hi)
    seed_diff = float(np.abs(r0 - r1).max()) if len(out_pos) else 0.0
    snap_err = float(np.abs(snapped - mean).max()) if len(out_pos) else 0.0
    trust = "medium" if seed_diff <= 0.05 and snap_err <= 0.01 else "low"
    res = dict(ok=True, op=op, source="ab_genome_slot_walk",
               raw=[[round(float(v), 4) for v in r0],
                    [round(float(v), 4) for v in r1]],
               seed_diff_max=round(seed_diff, 4),
               snap_err=round(snap_err, 4),
               seeds_agree=bool(seed_diff <= 0.05),
               trust=trust, reliability=trust)
    res.update(extra(snapped, mean))
    if res.get("verified") is False:
        res["recommendation"] = "验算门未过,回退代码/LLM直算,勿采信"
    return res


def _num_list(task, key):
    v = task.get(key)
    if not isinstance(v, (list, tuple)) or not v:
        return None
    try:
        return [float(x) for x in v]
    except (TypeError, ValueError):
        return None


def _call_occlude(task):
    pos = _num_list(task, "positions") or _num_list(task, "visible")
    if pos is None:
        return dict(ok=False, error="OCCLUDE 需要 positions 可见位置列表[0,1]")
    L = len(pos)
    K = int(task.get("occluded", 4))
    P = int(task.get("predict", 5))
    if not (3 <= L <= 7) or not (1 <= K <= 4) or not (1 <= P <= 5) \
            or L + K + P > 16:
        return dict(ok=False, error="口径:可见长3-7/遮挡1-4/预测1-5,超界拒绝")
    if any(not (0.0 <= v <= 1.0) for v in pos):
        return dict(ok=False, error="位置须在[0,1]")
    T = L + K + P
    X = np.zeros((1, T, 6))
    X[0, :L, 0] = [2 * v - 1 for v in pos]
    X[0, :L, 1] = 1
    X[0, :L, 3] = 1
    X[0, L + K:, 5] = 1
    X = _apply_slot_walk(X)

    def extra(snapped, mean):
        steps = np.abs(np.diff(np.concatenate([[pos[-1]], snapped])))
        # 性质门: 原始输出在合法集内 + 步长不超过训练速度上限0.14(+余量)
        verified = bool(((mean >= 0) & (mean <= 1)).all()
                        and (steps <= 0.20).all())
        return dict(positions=[round(float(v), 4) for v in snapped],
                    verified=verified,
                    note="遮挡位ch0是中枢slot_walk外推填的,功劳打折;"
                         "实测弱于外推本身,勿采信")
    return _world_result("OCCLUDE", X, list(range(L + K, T)), 0.0, 1.0, extra)


def _call_intervene(task):
    acts = _num_list(task, "actions")
    if acts is None or "x0" not in task:
        return dict(ok=False, error="INTERVENE 需要 x0 和 actions 列表")
    x0 = float(task["x0"])
    S = len(acts)
    if not (3 <= S <= 9) or not (-0.5 <= x0 <= 0.5) \
            or any(not (-1.0 <= a <= 1.0) for a in acts):
        return dict(ok=False, error="口径:x0[-0.5,0.5]/动作长3-9每步[-1,1],超界拒绝")
    T = 1 + S + 1
    X = np.zeros((1, T, 6))
    X[0, 0] = [x0, 1, 0, 1, 0, 0]
    X[0, 1:1 + S, 0] = acts
    X[0, 1:1 + S, 1] = 1
    X[0, 1:1 + S, 2] = 1
    X[0, -1, 5] = 1

    def extra(snapped, mean):
        y = float(snapped[0])
        return dict(y=round(y, 4), xf=round(2 * y - 1, 4),
                    verified=bool(0.0 <= mean[0] <= 1.0),
                    note="y=(xf+1)/2;verified只查原始输出在合法集[0,1],"
                         "动力学本身中枢不代算")
    return _world_result("INTERVENE", X, [T - 1], 0.0, 1.0, extra)


def _call_plan(task):
    winds = _num_list(task, "winds")
    if winds is None or "start" not in task or "target" not in task:
        return dict(ok=False, error="PLAN 需要 start/target/winds")
    s, g = float(task["start"]), float(task["target"])
    L = len(winds)
    if not (3 <= L <= 7) or not (0.1 <= s <= 0.9) or not (0.1 <= g <= 0.9) \
            or any(not (-0.08 <= w <= 0.08) for w in winds):
        return dict(ok=False,
                    error="口径:start/target[0.1,0.9]/winds长3-7每步[-0.08,0.08],超界拒绝")
    T = 2 + 2 * L
    X = np.zeros((1, T, 6))
    X[0, 0] = [2 * s - 1, 1, 0, 1, 0, 0]
    X[0, 1] = [2 * g - 1, 1, 0, 0, 1, 0]
    X[0, 2:2 + L, 0] = np.array(winds) * 5
    X[0, 2:2 + L, 1] = 1
    X[0, 2:2 + L, 2] = 1
    X[0, 2 + L:, 5] = 1

    def extra(snapped_y, mean_y):
        a_raw = 2 * mean_y - 1
        acts = np.clip(a_raw, -0.95, 0.95)
        # 性质门: 动作代回已知动力学仿真, 看终点/路径 (只验算不改动作)
        x, path = s, []
        for t in range(L):
            x = 0.75 * x + 0.45 * acts[t] - 0.25 * x ** 2 + winds[t]
            path.append(x)
        ref = s + (g - s) * np.arange(1, L + 1) / L
        final_err = abs(x - g)
        path_mae = float(np.abs(np.array(path) - ref).mean())
        return dict(actions=[round(float(v), 4) for v in acts],
                    sim_final_err=round(float(final_err), 4),
                    sim_path_mae=round(path_mae, 4),
                    verified=bool(final_err < 0.1 and path_mae < 0.1),
                    note="verified=动作代回动力学仿真终点误差<0.1且路径MAE<0.1"
                         "(中枢只验算,不代算动作)")
    # 吸附在 y 空间 clip[0.025,0.975] 等价动作 clip[-0.95,0.95]
    return _world_result("PLAN", X, list(range(2 + L, T)), 0.025, 0.975, extra)


def call_a(op, task):
    """子任务A 接口: call_a(op, task_dict) -> dict (风格同 ab_hub.call)。"""
    if not isinstance(task, dict):
        return dict(ok=False, error="task 须为 dict")
    if op == "SYM_COPY":
        return _call_sym_copy(task)
    if op in ("SYM_CASE", "SYM_NEXT", "SYM_TONE_STRIP"):
        return _call_sym_genome_task(op, task)
    if op == "OCCLUDE":
        return _call_occlude(task)
    if op == "INTERVENE":
        return _call_intervene(task)
    if op == "PLAN":
        return _call_plan(task)
    return dict(ok=False, error=f"hub_wire_a 不管 {op},拒绝硬凑")

# ---------------- 端到端实测 (新种子, 原任务生成分布) ----------------
# 生成器移植自 ab_symbols.make_task / loop_ab66 make_world, 只用于出题判分,
# 不参与 call_a 推理。


def _make_world_test(task, rng, n, spec):
    if task == "OCCLUDE":
        L, K, P = spec
        T = L + K + P
        X = np.zeros((n, T, 6)); Y = np.zeros((n, T)); M = np.zeros((n, T))
        for i in range(n):
            x = rng.uniform(0.15, 0.85)
            v = rng.choice([-1, 1]) * rng.uniform(0.06, 0.14)
            traj = []
            for _ in range(T):
                traj.append(x)
                x = x + v
                if x > 1:
                    x, v = 2 - x, -v
                elif x < 0:
                    x, v = -x, -v
            traj = np.array(traj)
            X[i, :L, 0] = 2 * traj[:L] - 1
            X[i, :L, 1] = 1; X[i, :L, 3] = 1
            X[i, L + K:, 5] = 1
            Y[i, L + K:] = traj[L + K:]; M[i, L + K:] = 1
        return X, Y, M
    if task == "INTERVENE":
        (S,) = spec
        T = 1 + S + 1
        X = np.zeros((n, T, 6)); Y = np.zeros((n, T)); M = np.zeros((n, T))
        x = rng.uniform(-0.5, 0.5, n)
        acts = rng.uniform(-1, 1, (n, S))
        X[:, 0, 0] = x; X[:, 0, 1] = 1; X[:, 0, 3] = 1
        X[:, 1:1 + S, 0] = acts; X[:, 1:1 + S, 1] = 1; X[:, 1:1 + S, 2] = 1
        xf = x.copy()
        for t in range(S):
            xf = np.tanh(1.6 * xf + 0.8 * acts[:, t] + 0.5 * xf * acts[:, t])
        X[:, -1, 5] = 1
        Y[:, -1] = (xf + 1) / 2; M[:, -1] = 1
        return X, Y, M
    if task == "PLAN":
        (L,) = spec
        T = 2 + 2 * L
        X = np.zeros((n, T, 6)); Y = np.zeros((n, T)); M = np.zeros((n, T))
        s = np.zeros(n); g = np.zeros(n)
        winds = np.zeros((n, L)); acts = np.zeros((n, L))
        for i in range(n):
            for _ in range(200):
                si, gi = rng.uniform(0.1, 0.9), rng.uniform(0.1, 0.9)
                w = rng.uniform(-0.08, 0.08, L)
                r = si + (gi - si) * np.arange(1, L + 1) / L
                prev = np.concatenate([[si], r[:-1]])
                a = (r - 0.75 * prev + 0.25 * prev ** 2 - w) / 0.45
                if np.abs(a).max() < 0.95:
                    break
            s[i], g[i], winds[i], acts[i] = si, gi, w, a
        X[:, 0, 0] = 2 * s - 1; X[:, 0, 1] = 1; X[:, 0, 3] = 1
        X[:, 1, 0] = 2 * g - 1; X[:, 1, 1] = 1; X[:, 1, 4] = 1
        X[:, 2:2 + L, 0] = winds * 5; X[:, 2:2 + L, 1] = 1
        X[:, 2:2 + L, 2] = 1
        X[:, 2 + L:, 5] = 1
        Y[:, 2 + L:] = (acts + 1) / 2; M[:, 2 + L:] = 1
        return X, Y, M
    raise ValueError(task)


def _self_test():
    base = 20261225  # 新种子, 与训练/存档 split 种子不重叠
    print(f"== hub_wire_a 端到端实测 (新种子 {base}, 每档100题) ==")
    # SYM_COPY len7 (val_long 口径), 源符号均匀233含重复
    rng = np.random.default_rng(base)
    src = rng.integers(0, VOCAB, (100, 7))
    out, per_seed, _margin = _sym_copy_batch(src)
    pos = float((out == src).mean())
    whole = float((out == src).all(1).mean())
    per = [round(float((per_seed[i] == src).all(1).mean()), 2)
           for i in range(len(_SYM_SEEDS))]
    agree = (per_seed == out[None]).all(axis=(0, 2))
    print(f"SYM_COPY len7: 逐位exact {pos:.4f} 整串exact {whole:.2f} "
          f"(100题整对{int(whole * 100)}) 每种子整串 {per} "
          f"四种子全一致 {int(agree.sum())}/100 其中整对 "
          f"{int((agree & (out == src).all(1)).sum())}")
    for L in (3, 4, 5, 6):
        rng = np.random.default_rng(base + L)
        src_l = rng.integers(0, VOCAB, (100, L))
        out_l, _, _ = _sym_copy_batch(src_l)
        print(f"  附 len{L}: 逐位exact {float((out_l == src_l).mean()):.4f} "
              f"整串 {float((out_l == src_l).all(1).mean()):.2f}")
    # 世界三档 val_long 口径
    specs = {"OCCLUDE": (7, 4, 5), "INTERVENE": (9,), "PLAN": (7,)}
    for idx, op in enumerate(("OCCLUDE", "INTERVENE", "PLAN")):
        rng = np.random.default_rng(base + 100 + idx)
        X, Y, M = _make_world_test(op, rng, 100, specs[op])
        X = _apply_slot_walk(X)
        raws = _world_raws(op, X)
        mean = np.mean(raws, axis=0)
        lo, hi = (0.025, 0.975) if op == "PLAN" else (0.0, 1.0)
        snapped = np.clip(mean, lo, hi)
        m = M > 0
        err = (snapped - Y)[m]
        whole_q = np.array([np.abs(snapped[i][M[i] > 0]
                                   - Y[i][M[i] > 0]).max() < 0.05
                            for i in range(100)])
        qdiff = np.array([np.abs(raws[0][i][M[i] > 0]
                                 - raws[1][i][M[i] > 0]).max()
                          for i in range(100)])
        qsnap = np.array([np.abs(snapped[i][M[i] > 0]
                                 - mean[i][M[i] > 0]).max()
                          for i in range(100)])
        med = (qdiff <= 0.05) & (qsnap <= 0.01)
        print(f"{op} {specs[op]}: 逐位tol@0.05 {float((np.abs(err) < 0.05).mean()):.4f} "
              f"整题exact {int(whole_q.sum())}/100 MAE {float(np.abs(err).mean()):.4f} "
              f"R2 {1 - float((err ** 2).mean()) / float(Y[m].var()):.4f} "
              f"trust=medium {int(med.sum())}/100 其中整题exact "
              f"{int((med & whole_q).sum())}")
    # 接口冒烟 + 拒绝检查
    for op, task in [
            ("SYM_COPY", {"text": "a+b=√πx"}),
            ("SYM_COPY", {"text": "Hello"}),
            ("SYM_COPY", {"text": "abcdefgh"}),
            ("SYM_COPY", {"text": "世界abc"}),
            ("SYM_CASE", {"text": "Hello"}),
            ("SYM_TONE_STRIP", {"text": "āáǎà"}),
            ("SYM_NEXT", {"text": "xyz"}),
            ("OCCLUDE", {"positions": [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8],
                         "occluded": 4, "predict": 5}),
            ("INTERVENE", {"x0": 0.1, "actions": [0.5, -0.2, 0.3, 0.0, 0.9]}),
            ("PLAN", {"start": 0.2, "target": 0.8,
                      "winds": [0.01, -0.02, 0.0, 0.03, -0.01, 0.02, 0.0]}),
            ("PLAN", {"start": 0.2, "target": 0.8, "winds": [0.5] * 7}),
            ("COPY", {"values": [0.1, 0.2, 0.3]})]:
        print(op, json.dumps(call_a(op, task), ensure_ascii=False))


if __name__ == "__main__":
    _self_test()
