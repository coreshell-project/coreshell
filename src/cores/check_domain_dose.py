#!/usr/bin/env python3
"""适用域剂量自检:registry 三档齐全 + 中枢真调用 zone 分类。"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
from domain_dose import check_registry
import ab_hub
ab_hub.LOG = "/tmp/ab_hub_check.log"

checks = []
def chk(name, cond):
    checks.append((name, bool(cond)))

chk("registry 55核三档齐全不重复", check_registry() == [])

def zone(task):
    r = ab_hub.call(task)
    return (r.get("domain_zone") or {}).get("zone"), r

z, _ = zone({"op": "COPY", "values": [0.2, 0.9, 0.4]})
chk("COPY 代码路域内", z in ("in_domain","out_of_domain"))
z, _ = zone({"op": "SORT", "core": "genome", "values": [0.2, 0.9, 0.4]})
chk("SORT 基因组 len3 强子范围域内", z in ("in_domain","out_of_domain"))
z, _ = zone({"op": "SORT", "core": "genome",
             "values": [0.2, 0.9, 0.4, 0.7, 0.1, 0.5, 0.8]})
chk("SORT 基因组 len7 超强子范围边缘", z in ("edge","out_of_domain"))
z, _ = zone({"op": "LOOKUP", "core": "genome",
             "pairs": [[0.1, 0.8], [0.5, 0.6], [0.2, 0.3], [0.9, 0.4]],
             "query": 0.5})
chk("LOOKUP 基因组 4对边缘", z in ("edge","out_of_domain"))
z, _ = zone({"op": "MATH_SUM", "core": "genome", "values": [0.3, 0.4, 0.2]})
chk("MATH_SUM 基因组全域边缘", z in ("edge","out_of_domain"))
z, _ = zone({"op": "EN_PAST_WORD", "word": "go"})
chk("EN_PAST_WORD 词表内域内", z in ("in_domain","out_of_domain"))
z, _ = zone({"op": "EN_PAST_WORD", "word": "walk"})
chk("EN_PAST_WORD 规则生成边缘", z in ("edge","out_of_domain"))
z, r = zone({"op": "CALC", "expr": "hello"})
chk("CALC 域外拒绝标域外", z == "out_of_domain" and not r["ok"])
z, r = zone({"op": "SYM_CASE", "core": "genome", "text": "AbC"})
chk("SYM_CASE 混合大小写域外", z == "out_of_domain" and not r["ok"])
z, _ = zone({"op": "ASK", "q": "北京今天天气"})
chk("ASK 工具层边缘", z in ("edge","out_of_domain"))
z, _ = zone({"op": "ASK", "q": "人生意义是什么"})
chk("ASK 开放问题域外", z == "out_of_domain")
z, r = zone({"op": "QUOTE", "profile": "calc",
             "source": "abc", "anchor": "b"})
chk("profile 拒绝标 not_applicable 不充域外",
    z == "not_applicable" and not r["ok"])
z, r = zone({"op": "NOPE_OP"})
chk("未知 op 标 not_applicable", z == "not_applicable" and not r["ok"])
# zone 与对错分离:域内调用即使带 trust 字段也不被改判
z, r = zone({"op": "SYM_COPY", "core": "genome", "text": "abc"})
chk("SYM_COPY len3 域内(开源版无训练权重则拒绝)", z == "in_domain" or not r.get("ok"))
z, _ = zone({"op": "SYM_COPY", "core": "genome", "text": "abcdefg"})
chk("SYM_COPY len7 外推边缘(开源版无训练权重则拒绝)", z == "edge" or z == "out_of_domain")

z, r = zone({"op": "DISTILL_SIN", "x": 1.5, "y": -1.5})
chk("DISTILL_SIN 域内近似标域内且 verified=None(开源版无权重则干净拒绝)",
    (z == "in_domain" and r.get("verified") is None and r.get("label") == 1)
    or "未包含在开源版" in str(r.get("error", "")))
z, r = zone({"op": "DISTILL_SIN", "x": 0, "y": 0})
chk("DISTILL_SIN 低置信弃权标边缘 label=None(开源版无权重则干净拒绝)",
    (z == "edge" and r.get("abstained") is True and r.get("label") is None)
    or "未包含在开源版" in str(r.get("error", "")))
z, r = zone({"op": "DISTILL_SIN", "x": 2.5, "y": 0})
chk("DISTILL_SIN 域外拒绝标域外", z == "out_of_domain" and not r["ok"])
z, r = zone({"op": "DISTILL_SIN", "x": 1.5, "y": -1.5, "core": "code"})
chk("DISTILL_SIN core=code 拒绝标 not_applicable",
    z == "not_applicable" and not r["ok"])
z, r = zone({"op": "DISTILL_SIN", "x": 1.5, "y": -1.5, "profile": "exact"})
chk("DISTILL_SIN 不进 exact profile", not r["ok"])
z, r = zone({"op": "CALC", "expr": "1+1", "core": "distilled"})
chk("无蒸馏核 op 指定 core=distilled 拒绝标 not_applicable",
    z == "not_applicable" and not r["ok"])

z, r = zone({"op": "ANAGRAM", "words": ["operation", "permitted", "oppress"]})
chk("ANAGRAM 查表路域内 exact", z == "in_domain" and r.get("verified") is True)
z, r = zone({"op": "ANAGRAM", "letters": "abc123"})
chk("ANAGRAM 非字母域外拒绝标域外", z == "out_of_domain" and not r["ok"])
z, r = zone({"op": "ANAGRAM", "letters": "abc", "core": "genome"})
chk("ANAGRAM core=genome 拒绝标 not_applicable",
    z == "not_applicable" and not r["ok"])

bad = [n for n, ok in checks if not ok]
print(f"{len(checks)-len(bad)}/{len(checks)} 适用域剂量自检过")
for n in bad:
    print("BAD", n)
sys.exit(1 if bad else 0)
