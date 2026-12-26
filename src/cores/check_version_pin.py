#!/usr/bin/env python3
"""任务级版本钉住自检(2026-12-26 用户批准)。

隔离临时 registry/store:玩具核 v1 任务中途登记 v2,在跑任务仍用
v1、新任务用 v2;中途 deprecate 后续节点拒绝(钉版不绕过停用);
中途 rollback 立即生效(safety_override);checkpoint 续跑不换版;
code mode 同口径;spec/program 自带快照拒绝防伪造旧版。
生产 registry/计数不动。
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

TMP = tempfile.mkdtemp(prefix="coreshell-pin-check-")
os.environ["CORESHELL_LIFECYCLE_ROOT"] = os.path.join(TMP, "store")
os.environ["CORESHELL_REGISTRY"] = os.path.join(TMP, "registry.json")
os.environ["CORESHELL_SCHEMAS_DIR"] = os.path.join(TMP, "schemas")
json.dump({"cores": [{"id": "COPY", "type": "genome", "enabled": True,
                      "version": 1, "provenance": "evolved",
                      "domain": "序列", "reliable": "登记口径",
                      "interface": {"input": "values", "output": "result",
                                    "state": "无", "halt": "单次",
                                    "example_task": {"op": "COPY",
                                                     "values": [0.1]}}}]},
          open(os.environ["CORESHELL_REGISTRY"], "w"))

import lifecycle as lc  # noqa: E402
import ab_hub  # noqa: E402
from task_graph import run_task, register_model  # noqa: E402
from code_mode import run_program  # noqa: E402
ab_hub.LOG = os.path.join(TMP, "hub.log")

checks = []


def chk(name, cond):
    checks.append((name, bool(cond)))
    print(("ok  " if cond else "FAIL"), name)


def manifest(code, expected):
    return {
        "op": "PIN_TOY", "tier": "玩具核", "domain": "text 字符串",
        "reliable": "域内 exact,非字符串拒绝",
        "interface": {"input": "text: str", "output": "result: str",
                      "state": "无状态", "halt": "单次返回,域外拒绝",
                      "example_task": {"op": "PIN_TOY", "text": "abc"}},
        "provenance": "code", "side_effect": "none", "role": "exact",
        "domain_dose": {"in_domain": "字符串", "edge": "空串",
                        "out_of_domain": "非字符串拒绝"},
        "verifier": {
            "cases": [{"input": {"text": "abc"}, "expected": expected("abc")},
                      {"input": {"text": "核壳"}, "expected": expected("核壳")},
                      {"input": {"text": ""}, "expected": expected("")}],
            "reject_cases": [{"text": 123}, {}]},
        "impl": {"kind": "python", "code": code},
    }


V1 = ("def run(task):\n"
      "    t = task.get('text')\n"
      "    if not isinstance(t, str):\n"
      "        raise ValueError('text 须是字符串')\n"
      "    return t[::-1]\n")
V2 = ("def run(task):\n"
      "    t = task.get('text')\n"
      "    if not isinstance(t, str):\n"
      "        raise ValueError('text 须是字符串')\n"
      "    return t[::-1].upper()\n")


def register_version(code, expected):
    r = lc.propose(manifest(code, expected), caller="operator")
    assert r["ok"], r
    v = lc.verify(r["proposal_id"], caller="operator")
    assert v["passed"], v
    g = lc.register(r["proposal_id"], caller="operator")
    assert g["ok"], g
    return g["version"]


chk("登记 v1", register_version(V1, lambda t: t[::-1]) == 1)
chk("单次 call 用当前版 v1",
    ab_hub.call({"op": "PIN_TOY", "text": "abc"}).get("result") == "cba")

# 1 任务中途登记 v2:在跑任务钉 v1,新任务用 v2
register_model("registrar", lambda name, prompt, ctx: (
    register_version(V2, lambda t: t[::-1].upper()),
    {"text": "registered v2", "cost": 1})[1])
spec = {"id": "pin1", "nodes": [
    {"id": "a", "kind": "core", "task": {"op": "PIN_TOY", "text": "abc"}},
    {"id": "m", "kind": "model", "model": "registrar", "prompt": "go",
     "depends_on": ["a"]},
    {"id": "b", "kind": "core", "task": {"op": "PIN_TOY", "text": "abc"},
     "depends_on": ["m"]}]}
r = run_task(spec)
chk("中途登记 v2 在跑任务仍 v1",
    r["ok"] and r["artifacts"]["a"]["result"]["result"] == "cba"
    and r["artifacts"]["b"]["result"]["result"] == "cba"
    and r["artifacts"]["b"]["core_version"] == 1
    and r["artifacts"]["b"]["pinned"] is True
    and r["artifacts"]["b"]["pinned_version"] == 1)
chk("任务结果带 version_snapshot",
    r["version_snapshot"]["PIN_TOY"]["version"] == 1
    and r["version_snapshot"]["PIN_TOY"]["lifecycle"] is True)
chk("新单次 call 用 v2",
    ab_hub.call({"op": "PIN_TOY", "text": "abc"}).get("result") == "CBA")
r2 = run_task({"id": "pin2", "nodes": [
    {"id": "a", "kind": "core", "task": {"op": "PIN_TOY", "text": "abc"}}]})
chk("新任务快照 v2 并用 v2",
    r2["ok"] and r2["version_snapshot"]["PIN_TOY"]["version"] == 2
    and r2["artifacts"]["a"]["result"]["result"] == "CBA")

# 2 checkpoint 续跑不换版:先失败停在模型节点,登记 v3 后续跑仍 v2
ck = os.path.join(TMP, "ck.json")
spec3 = {"id": "pin3", "nodes": [
    {"id": "a", "kind": "core", "task": {"op": "PIN_TOY", "text": "abc"}},
    {"id": "m", "kind": "model", "model": "late", "prompt": "go",
     "depends_on": ["a"]},
    {"id": "b", "kind": "core", "task": {"op": "PIN_TOY", "text": "abc"},
     "depends_on": ["m"]}]}
r3 = run_task(spec3, ck)
chk("首跑停在无适配器节点且快照 v2",
    not r3["ok"] and r3["version_snapshot"]["PIN_TOY"]["version"] == 2)
register_version(V1, lambda t: t[::-1])  # v3,行为同 v1
register_model("late", lambda name, prompt, ctx: {"text": "ok", "cost": 1})
r3b = run_task(spec3, ck)
chk("续跑带旧快照仍用 v2 不换 v3",
    r3b["ok"] and r3b["version_snapshot"]["PIN_TOY"]["version"] == 2
    and r3b["artifacts"]["b"]["result"]["result"] == "CBA"
    and r3b["artifacts"]["b"]["core_version"] == 2)

# 3 rollback 安全动作立即生效:快照 v3,中途回滚 v2,后续节点用 v2
register_model("rollbacker", lambda name, prompt, ctx: (
    lc.rollback("PIN_TOY", 2, caller="owner"),
    {"text": "rolled back", "cost": 1})[1])
r4 = run_task({"id": "pin4", "nodes": [
    {"id": "a", "kind": "core", "task": {"op": "PIN_TOY", "text": "abc"}},
    {"id": "m", "kind": "model", "model": "rollbacker", "prompt": "go",
     "depends_on": ["a"]},
    {"id": "b", "kind": "core", "task": {"op": "PIN_TOY", "text": "abc"},
     "depends_on": ["m"]}]})
chk("中途 rollback 立即生效 safety_override",
    r4["ok"] and r4["artifacts"]["a"]["core_version"] == 3
    and r4["artifacts"]["b"]["core_version"] == 2
    and r4["artifacts"]["b"]["result"]["result"] == "CBA"
    and r4["artifacts"]["b"]["safety_override"] is True
    and r4["artifacts"]["b"]["pinned"] is False)

# 4 deprecate 立即生效:钉版不绕过停用
register_model("deprecator", lambda name, prompt, ctx: (
    lc.deprecate("PIN_TOY", caller="owner"),
    {"text": "deprecated", "cost": 1})[1])
r5 = run_task({"id": "pin5", "nodes": [
    {"id": "a", "kind": "core", "task": {"op": "PIN_TOY", "text": "abc"}},
    {"id": "m", "kind": "model", "model": "deprecator", "prompt": "go",
     "depends_on": ["a"]},
    {"id": "b", "kind": "core", "task": {"op": "PIN_TOY", "text": "abc"},
     "depends_on": ["m"]}]})
chk("中途 deprecate 后续节点拒绝",
    not r5["ok"] and r5["failed_node"] == "b"
    and "已停用" in r5["error"])
lc.rollback("PIN_TOY", 2, caller="owner")  # 恢复启用 v2

# 5 code mode 同口径:步间登记新版不影响在跑程序
state = {"n": 0}


def hooked_call(task, pin):
    r = ab_hub.call(task, _pin=pin)
    state["n"] += 1
    if state["n"] == 1:
        register_version(V1, lambda t: t[::-1])  # v4
    return r


prog = {"steps": [{"op": "PIN_TOY", "text": "abc"},
                  {"op": "PIN_TOY", "text": "abc"}]}
r6 = run_program(prog, hooked_call, snapshot_fn=ab_hub.version_snapshot)
chk("code mode 中途登记 v4 仍钉 v2",
    r6["ok"] and r6["version_snapshot"]["PIN_TOY"]["version"] == 2
    and [s["result"]["result"] for s in r6["steps"]] == ["CBA", "CBA"]
    and [s["core_version"] for s in r6["steps"]] == [2, 2])
r7 = ab_hub.run_program(prog)
chk("ab_hub.run_program 新程序用 v4 带快照",
    r7["ok"] and r7["version_snapshot"]["PIN_TOY"]["version"] == 4
    and [s["result"]["result"] for s in r7["steps"]] == ["cba", "cba"])

# 6 防伪造:spec/program/步内自带快照拒绝
chk("task spec 自带快照拒绝",
    not run_task({"id": "x", "version_snapshot": {}, "nodes": [
        {"id": "a", "kind": "core",
         "task": {"op": "PIN_TOY", "text": "abc"}}]})["ok"])
chk("program 自带快照拒绝",
    not run_program({"version_snapshot": {}, "steps": [
        {"op": "PIN_TOY", "text": "abc"}]},
        hooked_call, snapshot_fn=ab_hub.version_snapshot)["ok"])
chk("步内自带 pin 拒绝",
    not run_program({"steps": [
        {"op": "PIN_TOY", "text": "abc", "_version_pin": {"version": 1}}]},
        hooked_call, snapshot_fn=ab_hub.version_snapshot)["ok"])

# 7 静态核快照账本口径
snap = ab_hub.version_snapshot(["COPY", "NOPE_OP"])
chk("静态核快照记 registry version/enabled",
    snap["COPY"] == {"version": 1, "enabled": True, "lifecycle": False}
    and snap["NOPE_OP"]["unknown"] is True)

failed = [n for n, ok in checks if not ok]
print(f"{len(checks) - len(failed)}/{len(checks)} version_pin checks ok")
sys.exit(1 if failed else 0)
