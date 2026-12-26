#!/usr/bin/env python3
"""核壳 profile 核组合(借件②,2026-12-26 落地)。

不同任务装不同核集:调用方在 task 里带 profile 名,中枢分发前按
profile 过滤。不带 profile = full(向后兼容,旧调用行为不变)。
未知 profile 直接拒绝,不猜、不回退 full——装错核集比拒绝更危险。

profile 定义只管「哪类核能进」,不改核本身:
  full     全部(默认)
  exact    只许代码/查表/路由器:core=genome 拒绝,无代码对照的
           基因组 op 拒绝(EN_PAST 基因组 op 拒绝,真实单词走
           EN_PAST_WORD)。给要域内 100% 承诺的调用方。
  research 全部,且基因组对照显式可用(与 full 的区别只在意图标注:
           事件流带 profile,coreness 可按 research 单独统计,
           不把研究对照混进生产核化率)。
  text     文本/符号/引用小集:QUOTE、SYM_*、EN_*、ANAGRAM、ASK。
  calc     计算小集:CALC、DATE、STATS、CONVERT、BASE、
           ROUTE_GRID、ASK。

判定输入由中枢传入(code_core_ops / lookup_ops / mapping_ops),
本文件不复制注册表,注册表变了 profile 自动跟随。
"""

LOOKUP_OPS = ("DATE", "STATS", "EN_FORM", "BASE", "CALC", "CONVERT",
              "ROUTE_GRID", "EN_PAST_WORD", "ASK", "ANAGRAM", "CODE_SYNTH", "THEOREM", "ALGORITHM",
              "CODE_GRAMMAR", "EN_GRAMMAR", "ZH_GRAMMAR", "GAOKAO", "ZH_VOCAB")

PROFILES = {
    "full": "全部核(默认,不带 profile 等同此档)",
    "exact": "只许代码/查表/编译/路由器,基因组核不进",
    "research": "全部核,基因组对照显式可用,事件单独标注",
    "text": "文本小集:QUOTE/SYM_*/EN_*/ANAGRAM/ASK/语法三核",
    "calc": "计算小集:CALC/DATE/STATS/CONVERT/BASE/ROUTE_GRID/ASK/BINADD/CODE_SYNTH",
}

_TEXT_PREFIXES = ("SYM_", "EN_")
_TEXT_OPS = ("QUOTE", "ASK", "ANAGRAM", "CODE_GRAMMAR", "EN_GRAMMAR", "ZH_GRAMMAR", "GAOKAO", "ZH_VOCAB")
_CALC_OPS = ("CALC", "DATE", "STATS", "CONVERT", "BASE", "ROUTE_GRID", "ASK",
             "BINADD", "CODE_SYNTH", "THEOREM", "ALGORITHM", "GAOKAO")


def check(profile, op, core, code_core_ops, mapping_ops=(),
          compiled_ops=(), lifecycle_exact_ops=()):
    """返回 (allowed: bool, reason: str)。profile=None 视为 full。"""
    if profile is None:
        profile = "full"
    if profile not in PROFILES:
        return False, (f"未知 profile {profile!r},只认 "
                       + "/".join(PROFILES) + ";拒绝不回退 full")
    if profile in ("full", "research"):
        return True, ""
    if profile == "exact":
        if core == "genome":
            return False, ("profile=exact 不装基因组核,core=genome 拒绝;"
                           "研究对照用 profile=research")
        if (op in code_core_ops or op in LOOKUP_OPS or op in mapping_ops
                or op in compiled_ops or op in lifecycle_exact_ops):
            return True, ""
        hint = ";真实英文单词走 EN_PAST_WORD" if op == "EN_PAST" else ""
        return False, (f"profile=exact 只许代码/查表核,{op} 无代码对照"
                       f"不进{hint}")
    if profile == "text":
        if core == "genome":
            return False, "profile=text 不装基因组对照,core=genome 拒绝"
        if op in _TEXT_OPS or (isinstance(op, str)
                               and op.startswith(_TEXT_PREFIXES)):
            return True, ""
        return False, f"profile=text 只装 QUOTE/SYM_*/EN_*/ANAGRAM/ASK,{op} 不进"
    if profile == "calc":
        if op in _CALC_OPS:
            return True, ""
        return False, (f"profile=calc 只装 {'/'.join(_CALC_OPS)},{op} 不进")
    return False, f"profile {profile} 未实现判定,拒绝"
