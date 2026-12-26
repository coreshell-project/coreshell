import copy
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from skill_compile import compile_skill, parse_skill
from task_graph import run_task, register_model

SKILL = """---
name: number-report
description: 排序求和后写一句报告
---
# 数字报告
先排序、再求和,两个数都由核算,模型只负责写句子,不许自己算。
```coreshell-template
{"params": {"values": {"type": "array", "required": true},
            "title": {"type": "string", "default": "报告"}},
 "budget": {"max_cost": 100},
 "nodes": [
  {"id": "sort1", "kind": "core",
   "task": {"op": "SORT", "values": {"$param": "values"}}},
  {"id": "sum1", "kind": "core", "depends_on": ["sort1"],
   "task": {"op": "MATH_SUM", "values": {"$ref": "sort1.result"}}},
  {"id": "draft", "kind": "model", "model": "model-a",
   "depends_on": ["sort1", "sum1"],
   "prompt": "{{title}}:排序 {sort1.result},和 {sum1.result}",
   "accept": {"contains": "和为14"}}]}
```
散文尾巴:验收不过就停,不许模型改数字凑验收。
"""

passed = []


def ok(name, cond, extra=""):
    assert cond, f"{name} 失败 {extra}"
    passed.append(name)


# 1 编译+真跑:参数保类型、默认值进 prompt、coreness 预期与实跑一致
register_model("model-a", lambda n, p, c: {"text": "和为14,已核对。",
                                           "cost": 5})
r = compile_skill(SKILL, {"values": [3, 1, 4, 1, 5]})
ok("compile", r["ok"], r)
ok("param-type", r["spec"]["nodes"][0]["task"]["values"] == [3, 1, 4, 1, 5])
ok("default-in-prompt", r["spec"]["nodes"][2]["prompt"].startswith("报告:"))
ok("provenance", r["provenance"]["skill"] == "number-report"
   and r["provenance"]["expected_coreness"]["core_share"] == round(2 / 3, 4))
run = run_task(r["spec"])
ok("run", run["ok"] and run["coreness"]["core_share"] == round(2 / 3, 4), run)

# 2 散文改动只动 prose_hash,模板/参数哈希不变(落后看得见)
r2 = compile_skill(SKILL.replace("不许自己算", "绝不许自己算"),
                   {"values": [3, 1, 4, 1, 5]})
ok("prose-hash", r2["provenance"]["prose_hash"]
   != r["provenance"]["prose_hash"]
   and r2["provenance"]["template_hash"] == r["provenance"]["template_hash"])

# 3 散文 skill 不编译不猜
r = compile_skill("# 纯散文\n看着办,临场发挥。")
ok("prose-only", not r["ok"] and "不编译" in r["error"])

# 4 参数侧拒绝:缺必填/类型错/未知/身份冒充/枚举外/声明未用
ok("missing", not compile_skill(SKILL, {})["ok"])
ok("type", not compile_skill(SKILL, {"values": "1,2"})["ok"])
ok("unknown-param",
   not compile_skill(SKILL, {"values": [1], "zzz": 1})["ok"])
bad = compile_skill(SKILL, {"values": [1], "caller": "owner"})
ok("identity-param", not bad["ok"] and "身份" in bad["error"])


def with_template(tpl):
    return "---\nname: t\n---\n散文\n```coreshell-template\n" \
        + json.dumps(tpl, ensure_ascii=False) + "\n```\n"


tpl = {"params": {"mode": {"type": "string", "enum": ["a", "b"],
                           "default": "a"}},
       "nodes": [{"id": "x", "kind": "core",
                  "task": {"op": "CALC", "expr": "1+1"}}]}
ok("unused-param", not compile_skill(with_template(tpl))["ok"])
tpl["nodes"][0]["task"]["expr"] = "{{mode}}+1"
ok("enum", not compile_skill(with_template(tpl), {"mode": "c"})["ok"])
ok("enum-ok", compile_skill(with_template(tpl), {"mode": "b"})["ok"])

# 5 节点侧拒绝:假 op/未声明依赖引用/环/accept 键/fallback 异 kind/重 id
base = {"nodes": [{"id": "x", "kind": "core",
                   "task": {"op": "CALC", "expr": "1+1"}}]}
t = copy.deepcopy(base); t["nodes"][0]["task"]["op"] = "FAKE_OP"
bad = compile_skill(with_template(t))
ok("fake-op", not bad["ok"] and "registry" in bad["error"])
t = copy.deepcopy(base)
t["nodes"].append({"id": "y", "kind": "core",
                   "task": {"op": "CALC", "expr": "{x.result}+1"}})
ok("stray-ref", not compile_skill(with_template(t))["ok"])
t = {"nodes": [
    {"id": "a", "kind": "core", "depends_on": ["b"],
     "task": {"op": "CALC", "expr": "1"}},
    {"id": "b", "kind": "core", "depends_on": ["a"],
     "task": {"op": "CALC", "expr": "2"}}]}
ok("cycle", not compile_skill(with_template(t))["ok"])
t = copy.deepcopy(base); t["nodes"][0]["accept"] = {"vibes": "good"}
ok("accept-key", not compile_skill(with_template(t))["ok"])
t = copy.deepcopy(base)
t["nodes"][0]["fallbacks"] = [{"kind": "model", "model": "m",
                               "prompt": "hi"}]
ok("fallback-kind", not compile_skill(with_template(t))["ok"])
t = {"nodes": [base["nodes"][0], base["nodes"][0]]}
ok("dup-id", not compile_skill(with_template(t))["ok"])
t = copy.deepcopy(base); t["nodes"][0]["task"]["expr"] = "{{nope}}"
ok("undeclared-placeholder", not compile_skill(with_template(t))["ok"])

# 6 模板块坏 JSON / 两个模板块
ok("bad-json", not compile_skill(
    "```coreshell-template\n{坏\n```")["ok"])
ok("two-blocks", not compile_skill(SKILL + SKILL)["ok"])
p = parse_skill(SKILL)
ok("parse", p["name"] == "number-report" and "coreshell" not in p["prose"])

print(f"skill_compile OK {len(passed)}/{len(passed)}: "
      + " ".join(passed))
