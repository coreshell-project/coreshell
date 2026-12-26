"""代码核：可精确化基因组档的确定性实现，域内 100%。
与基因组核同任务、双核并存，功劳标注代码核/非基因组。
中枢默认路由可靠的那个（本模块），基因组核留作研究对照。
每个函数输入域与 ab_hub.REGISTRY 对应 op 的 domain 一致，域外抛 ValueError 明说，不猜。
"""
import math
import statistics
import unicodedata

# ---- 序列 ----
def copy_core(xs): return list(xs)
def sort_core(xs): return sorted(xs)
def lookup_core(pairs, key):
    """pairs: [(k,v),...]，同键取最后一次（latest-wins，与 ab154 遗忘门协议一致）。查无抛 KeyError（弃权，不幻觉）。"""
    hit = [v for k, v in pairs if k == key]
    if not hit: raise KeyError(f"查无此键: {key}")
    return hit[-1]

# ---- 数学 ----
def math_sum(xs): return sum(xs) / 7.0          # 与基因组档输出缩放一致
def math_median(xs): return statistics.median(xs)
def math_parity(bits):
    if any(b not in (0, 1) for b in bits): raise ValueError("比特串只接受 0/1")
    return sum(bits) % 2

# ---- 技能 ----
def toolcall_core(pairs, key, delta):
    v = lookup_core(pairs, key) + delta
    return min(1.0, max(0.0, v))
def verify_core(values, claim):
    return 0.5 + (claim - statistics.fmean(values)) / 2.0

# ---- 汇编执行（MOV/ADD/SUB，操作数 0-9，无分支）----
def asm_exec_core(instructions):
    """instructions: [(op, operand),...]，首条 MOV。返回终值 R。"""
    if not instructions or instructions[0][0] != "MOV":
        raise ValueError("首条必须是 MOV")
    r = None
    for op, operand in instructions:
        if not (0 <= operand <= 9): raise ValueError(f"操作数域外: {operand}")
        if op == "MOV": r = operand
        elif op == "ADD": r += operand
        elif op == "SUB": r -= operand
        else: raise ValueError(f"不支持的指令: {op}（无 CMP/LOOP/BRANCH）")
    return r

# ---- Rust 匹配首命中 ----
def rs_match_core(arms, scrut):
    """arms: [(pat, out),...]，pat=-1 通配或 0-5。返回首命中臂 out，无命中抛 ValueError。"""
    for pat, out in arms:
        if pat == -1 or pat == scrut: return out
    raise ValueError("无命中臂")

# ---- 符号 ----
def sym_copy_core(s): return s
def sym_case_core(s):
    if not s.isalpha() or not (s.islower() or s.isupper()):
        raise ValueError("只接受纯小写或纯大写字母串，混合拒绝")
    return s.swapcase()
def sym_tone_strip_core(s):
    out = []
    for ch in s:
        base = "".join(c for c in unicodedata.normalize("NFD", ch)
                       if unicodedata.category(c) != "Mn")
        if base == ch and not ch.isascii():
            raise ValueError(f"非声调符号拒绝: {ch}")
        out.append(base)
    return "".join(out)
def sym_next_core(s):
    if not (s.islower() and s.isalpha()):
        raise ValueError("只接受小写字母串")
    return "".join(chr((ord(c) - 97 + 1) % 26 + 97) for c in s)

# ---- 查表类 ----
ZH_MEASURE_TABLE = {"纸": "张", "苹果": "个", "河": "条", "鸡蛋": "个", "桌子": "张",
                    "鱼": "条", "毛巾": "条", "床": "张", "西瓜": "个"}
def zh_measure_core(noun):
    if noun not in ZH_MEASURE_TABLE:
        raise ValueError(f"未登记名词拒绝: {noun}（只登记 9 个）")
    return ZH_MEASURE_TABLE[noun]

# ---- 世界三项（动力学与 loop_ab66/67 make_world 逐项核对，2026-12-26）----
def _reflect_step(x, v):
    """生成器同口径一步：先走 v，越界镜面反射并翻速。返回 (x', v')。"""
    x = x + v
    if x > 1:
        x, v = 2 - x, -v
    elif x < 0:
        x, v = -x, -v
    return x, v

def occlude_core(positions, occluded, predict):
    """可见位置[0,1]长>=3，遮挡>=0步，预测>=1步。
    动力学：等速运动，|v| 生成域 0.06-0.14，撞 [0,1] 边界镜面反射翻速。
    |v| 取可见差分最大值（反射步差分只会变小），初速方向两候选逐一
    重演可见段，能逐位复现者胜；复现不了（非等速反射轨迹）拒绝不猜。
    返回遮挡后 predict 步位置列表。"""
    pos = [float(p) for p in positions]
    if len(pos) < 3:
        raise ValueError("可见位置至少 3 个（定速度需两段差分）")
    if any(not (0.0 <= p <= 1.0) for p in pos):
        raise ValueError("位置须在[0,1]")
    occluded, predict = int(occluded), int(predict)
    if occluded < 0 or predict < 1:
        raise ValueError("occluded>=0 且 predict>=1")
    speed = max(abs(b - a) for a, b in zip(pos, pos[1:]))
    if speed <= 1e-12:
        raise ValueError("可见段静止，速度定不了，拒绝")
    if speed > 0.14 + 1e-9:
        raise ValueError(f"步长 {speed:.4f} 超生成域速度上限 0.14，拒绝")
    for v0 in (speed, -speed):
        x, v, ok = pos[0], v0, True
        for want in pos[1:]:
            x, v = _reflect_step(x, v)
            if abs(x - want) > 1e-9:
                ok = False
                break
        if ok:
            out = []
            for step in range(occluded + predict):
                x, v = _reflect_step(x, v)
                if step >= occluded:
                    out.append(x)
            return out
    raise ValueError("可见段不是等速镜面反射轨迹，拒绝不猜")

def intervene_core(x0, actions):
    """x0[-0.5,0.5]，动作长>=1 每步[-1,1]。
    动力学 xf=tanh(1.6x+0.8a+0.5xa) 逐步迭代，返回 (xf+1)/2（基因组口径）。"""
    x = float(x0)
    acts = [float(a) for a in actions]
    if not acts:
        raise ValueError("actions 不能为空")
    if not (-0.5 <= x <= 0.5):
        raise ValueError("x0 须在[-0.5,0.5]")
    if any(not (-1.0 <= a <= 1.0) for a in acts):
        raise ValueError("每步动作须在[-1,1]")
    for a in acts:
        x = math.tanh(1.6 * x + 0.8 * a + 0.5 * x * a)
    return (x + 1) / 2

def plan_core(start, target, winds):
    """start/target[0.1,0.9]，winds 长>=1 每步[-0.08,0.08]。
    参考轨迹 s->g 线性 L 步，动力学 x'=0.75x+0.45a-0.25x^2+w，
    逐步反解 a=(r-0.75prev+0.25prev^2-w)/0.45（prev 取参考轨迹前一点，
    与生成器同口径）。任一 |a|>=0.95 是生成器重采样排除的域外，拒绝。
    返回动作列表。"""
    s, g = float(start), float(target)
    w = [float(v) for v in winds]
    if not w:
        raise ValueError("winds 不能为空")
    if not (0.1 <= s <= 0.9) or not (0.1 <= g <= 0.9):
        raise ValueError("start/target 须在[0.1,0.9]")
    if any(not (-0.08 <= v <= 0.08) for v in w):
        raise ValueError("每步 wind 须在[-0.08,0.08]")
    L = len(w)
    ref = [s + (g - s) * (t + 1) / L for t in range(L)]
    acts = []
    for t in range(L):
        prev = s if t == 0 else ref[t - 1]
        a = (ref[t] - 0.75 * prev + 0.25 * prev ** 2 - w[t]) / 0.45
        if abs(a) >= 0.95:
            raise ValueError(f"反解动作 |a|={abs(a):.4f}>=0.95，生成域外拒绝")
        acts.append(a)
    return acts

# ---- 引用核（CPLM①，2026-12-26）：整段搬运原文，不生成不转述 ----
def _occurrences(source, needle):
    out, i = [], source.find(needle)
    while i != -1:
        out.append(i)
        i = source.find(needle, i + 1)
    return out

def quote_core(source, anchor=None, start_anchor=None, end_anchor=None,
               occurrence=None, context=0):
    """从 source 原文逐字切一段返回，带字符偏移供验算 source[start:end]==quote。
    anchor 模式：切 anchor 本身（context>0 时两侧各扩 context 字符，钳到边界）。
    span 模式：start_anchor 起、end_anchor 止（含两端锚点）。
    锚点找不到拒绝；多义（出现>1 次）且未给 occurrence（0 起）拒绝，不猜哪处。"""
    if not isinstance(source, str) or not source:
        raise ValueError("source 须是非空字符串")
    context = int(context)
    if context < 0:
        raise ValueError("context 不能为负")
    if anchor is not None:
        if start_anchor is not None or end_anchor is not None:
            raise ValueError("anchor 与 start/end_anchor 二选一")
        if not isinstance(anchor, str) or not anchor:
            raise ValueError("anchor 须是非空字符串")
        hits = _occurrences(source, anchor)
        if not hits:
            raise ValueError(f"锚点在原文中不存在，拒绝编造: {anchor[:40]!r}")
        if occurrence is None and len(hits) > 1:
            raise ValueError(f"锚点多义：出现 {len(hits)} 次，给 occurrence（0 起）指定哪处")
        occ = 0 if occurrence is None else int(occurrence)
        if not (0 <= occ < len(hits)):
            raise ValueError(f"occurrence {occ} 超出出现次数 {len(hits)}")
        start = max(0, hits[occ] - context)
        end = min(len(source), hits[occ] + len(anchor) + context)
        n_hits = len(hits)
    elif start_anchor is not None and end_anchor is not None:
        for name, a in (("start_anchor", start_anchor), ("end_anchor", end_anchor)):
            if not isinstance(a, str) or not a:
                raise ValueError(f"{name} 须是非空字符串")
        hits = _occurrences(source, start_anchor)
        if not hits:
            raise ValueError(f"start_anchor 在原文中不存在，拒绝编造: {start_anchor[:40]!r}")
        if occurrence is None and len(hits) > 1:
            raise ValueError(f"start_anchor 多义：出现 {len(hits)} 次，给 occurrence（0 起）指定哪处")
        occ = 0 if occurrence is None else int(occurrence)
        if not (0 <= occ < len(hits)):
            raise ValueError(f"occurrence {occ} 超出出现次数 {len(hits)}")
        start = hits[occ]
        tail = source.find(end_anchor, start + len(start_anchor))
        if tail == -1:
            raise ValueError(f"end_anchor 在 start_anchor 之后不存在: {end_anchor[:40]!r}")
        end = tail + len(end_anchor)
        start = max(0, start - context)
        end = min(len(source), end + context)
        n_hits = len(hits)
    else:
        raise ValueError("给 anchor，或同时给 start_anchor+end_anchor")
    quote = source[start:end]
    assert source[start:end] == quote  # 验算门：逐字一致才返回
    return dict(quote=quote, start=start, end=end, occurrences=n_hits,
                line_start=source.count("\n", 0, start) + 1,
                line_end=source.count("\n", 0, end) + 1)

CODE_CORES = {
    "COPY_CODE": copy_core, "SORT_CODE": sort_core, "LOOKUP_CODE": lookup_core,
    "MATH_SUM_CODE": math_sum, "MATH_MEDIAN_CODE": math_median, "MATH_PARITY_CODE": math_parity,
    "TOOLCALL_CODE": toolcall_core, "VERIFY_CODE": verify_core,
    "ASM_EXEC_CODE": asm_exec_core, "RS_MATCH_CODE": rs_match_core,
    "SYM_COPY_CODE": sym_copy_core, "SYM_CASE_CODE": sym_case_core,
    "SYM_TONE_STRIP_CODE": sym_tone_strip_core, "SYM_NEXT_CODE": sym_next_core,
    "ZH_MEASURE_CODE": zh_measure_core,
    "OCCLUDE_CODE": occlude_core, "INTERVENE_CODE": intervene_core,
    "PLAN_CODE": plan_core, "QUOTE_CODE": quote_core,
}
# EN_PAST 真实单词已有 EN_PAST_WORD 查表核，不重复建；动词码版是研究口径不入库。
# 世界三项已与 loop_ab66/67 make_world 逐项核对写核（2026-12-26）。
# BLOCK_JUDGE 感知裁判类，留研究线。
