import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema_export import build, FORMATS
tools = build()
names = [t["name"] for t in tools]
assert len(names) == len(set(names)), "工具名重复"
ops = {t["op"] for t in tools}
reg = json.load(open(os.path.join(os.path.dirname(__file__), "registry.json"), encoding="utf-8"))
expect = {c["id"][:-5] if c["id"].endswith("_CODE") else c["id"] for c in reg["cores"]}
assert ops == expect, (ops ^ expect)
# example_task 字段全被 schema 覆盖,required 不多不少
for c in reg["cores"]:
    op = c["id"][:-5] if c["id"].endswith("_CODE") else c["id"]
    t = next(x for x in tools if x["op"] == op)
    props = t["parameters"]["properties"]
    for f in c["interface"]["example_task"]:
        if f not in ("op", "core"):
            assert f in props, (op, f)
    for f in t["parameters"]["required"]:
        assert f in props, (op, f)
# 四格式可序列化且计数一致
for name, fn in FORMATS.items():
    out = fn(tools); json.dumps(out)
    n = len(out["functionDeclarations"]) if name == "gemini" else len(out)
    assert n == len(tools), (name, n)
# profile 过滤:exact 无 EN_PAST/BLOCK_JUDGE,有 QUOTE/ASK;calc 只剩计算集
exact = {t["op"] for t in build("exact")}
assert "EN_PAST" not in exact and "BLOCK_JUDGE" not in exact
assert "DISTILL_SIN" not in exact, "蒸馏近似核不进 exact"
assert "OCR" not in exact, "OCR感知近似核不进 exact"
assert "DISTILL_SIN" in ops
assert {"QUOTE", "ASK", "COPY", "CALC", "BINADD", "ANAGRAM", "CODE_SYNTH"} <= exact
assert len(tools) == 47, len(tools)
calc = {t["op"] for t in build("calc")}
assert calc == {"CALC", "DATE", "STATS", "CONVERT", "BASE", "ROUTE_GRID", "ASK", "BINADD", "CODE_SYNTH", "THEOREM", "ALGORITHM", "GAOKAO"}, calc
text = {t["op"] for t in build("text")}
assert "QUOTE" in text and "CALC" not in text
assert "ANAGRAM" in text and "ANAGRAM" not in calc
# core 参数只出现在双核 op
for t in tools:
    has = "core" in t["parameters"]["properties"]
    assert has == (t["op"] + "_CODE" in {c["id"] for c in reg["cores"]}
                   and t["op"] in {c["id"] for c in reg["cores"]}), t["op"]
print(f"schema_export OK: {len(tools)} tools, exact {len(exact)}, "
      f"text {len(text)}, calc {len(calc)}")
