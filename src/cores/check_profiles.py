#!/usr/bin/env python3
"""profile 核组合自测:真调用中枢,验放行/拒绝与向后兼容。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ab_hub import call

CASES = [
    # (task, 期望 ok, 说明)
    ({"op": "COPY", "values": [0.2, 0.9, 0.4]}, True, "不带 profile=full 向后兼容"),
    ({"op": "COPY", "values": [0.2, 0.9, 0.4], "profile": "exact"}, True,
     "exact 放代码核"),
    ({"op": "COPY", "values": [0.2, 0.9, 0.4], "core": "genome",
      "profile": "exact"}, False, "exact 拒基因组对照"),
    ({"op": "BLOCK_JUDGE", "profile": "exact"}, False,
     "exact 拒无代码对照的基因组 op(分发前拦,不进基因组)"),
    ({"op": "EN_PAST", "word": "go", "profile": "exact"}, False,
     "exact 拒 EN_PAST 基因组 op(提示走 EN_PAST_WORD)"),
    ({"op": "CALC", "expr": "2+3*4", "profile": "exact"}, True, "exact 放查表"),
    ({"op": "CALC", "expr": "2+3*4", "profile": "calc"}, True, "calc 放 CALC"),
    ({"op": "COPY", "values": [0.2, 0.9, 0.4], "profile": "calc"}, False,
     "calc 拒 COPY"),
    ({"op": "CALC", "expr": "2+3", "profile": "text"}, False, "text 拒 CALC"),
    ({"op": "QUOTE", "source": "abc核壳xyz", "anchor": "核壳",
      "profile": "text"}, True, "text 放 QUOTE"),
    ({"op": "COPY", "values": [0.2, 0.9, 0.4], "profile": "nope"}, False,
     "未知 profile 拒绝不回退 full"),
    ({"op": "COPY", "values": [0.2, 0.9, 0.4], "core": "genome",
      "profile": "research"}, False, "research 放基因组对照(开源版无训练权重,干净拒绝)"),
    ({"op": "ANAGRAM", "letters": "aelrst", "profile": "exact"}, True,
     "exact 放 ANAGRAM 查表核"),
    ({"op": "ANAGRAM", "letters": "aelrst", "profile": "text"}, True,
     "text 放 ANAGRAM"),
    ({"op": "ANAGRAM", "letters": "aelrst", "profile": "calc"}, False,
     "calc 拒 ANAGRAM"),
]

def main():
    bad = 0
    for task, want, desc in CASES:
        r = call(dict(task))
        got = bool(r.get("ok"))
        mark = "ok " if got == want else "FAIL"
        if got != want:
            bad += 1
        print(f"{mark} {desc}: ok={got} want={want} "
              f"profile={r.get('profile')} err={r.get('error', '')[:60]}")
    print(f"{len(CASES) - bad}/{len(CASES)} 过")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
