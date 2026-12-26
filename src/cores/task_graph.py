#!/usr/bin/env python3
"""任务图执行器(多模型多核分拆,2026-12-26 落地)。

协议第11节任务层的参考实现:大任务拆成 DAG,节点按性质派发——
精确子任务派核(ab_hub.call,默认代码核 exact),开放子任务派大模型
(适配器注册制,无适配器明说拒绝不代答),验收门在节点出口,
工件登记(哈希/产出者/输入哈希/验收结果),预算与检查点续跑。

节点格式:
  {"id": "sort1", "kind": "core", "task": {"op": "SORT", "values": [3,1,2]}}
  {"id": "draft", "kind": "model", "model": "model-a",
   "prompt": "按这些数字写一句:{sort1.result}", "depends_on": ["sort1"]}
  可选:accept {"contains": "..."} / {"equals": v} / {"regex": "..."} /
        {"min_length": n};fallbacks [同 kind 备选节点体,...] 显式换路,
        来源变化记进工件,不静默;cost 预算单位(核默认1,模型由适配器报)。

$ref:task 字段整值 {"$ref": "node.result"} 或 prompt 内 {node.answer}
占位,只能引用 depends_on 里的已验收工件。

任务级版本钉住:开始时快照所涉核版本(version_snapshot),整条任务
钉住快照版,中途 register 新版不影响在跑任务,新任务才用新版;
deprecate/rollback 安全动作例外立即生效(见 lifecycle 钉版语义)。
checkpoint 带快照,续跑不换版。快照只由壳生成,spec 自带拒绝。

模型适配器:model_fn(name, prompt, ctx) -> {"text": str, "cost": float}
ctx 含 task_id/node_id/上游工件。真实接入时每家模型一个适配器,
声明格式走 schema_export;执行器不绑任何一家。
"""
import hashlib
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

_MODELS = {}
_TOOLS = {}


def register_tool(name, fn):
    """注册工具层核(外部 MCP 工具导入等)。fn(args, ctx)->结果 dict,
    须含 ok;verified/source/credit 随结果走,工具节点不算核节点,
    coreness 单独记 tool_nodes,不冒充精确核。"""
    _TOOLS[name] = fn


def register_model(name, fn):
    """注册大模型适配器。fn(name, prompt, ctx)->{text,cost}。"""
    _MODELS[name] = fn


def _hash(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False,
                                     sort_keys=True,
                                     default=str).encode()).hexdigest()[:16]


def _resolve(value, artifacts):
    if isinstance(value, dict) and set(value) == {"$ref"}:
        node, _, field = value["$ref"].partition(".")
        art = artifacts[node]
        return art["result"] if not field else art["result"].get(field) \
            if isinstance(art["result"], dict) else getattr(
                art["result"], field, None)
    if isinstance(value, dict):
        return {k: _resolve(v, artifacts) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve(v, artifacts) for v in value]
    if isinstance(value, str):
        def sub(m):
            node, field = m.group(1), m.group(2)
            art = artifacts[node]
            r = art["result"]
            v = r.get(field) if isinstance(r, dict) else r
            return str(v)
        return re.sub(r"\{(\w+)\.(\w+)\}", sub, value)
    return value


def _accept(spec, result):
    if not spec:
        return True, "无验收规格,默认过(登记在案)"
    text = result.get("text") or result.get("answer") or \
        json.dumps(result, ensure_ascii=False, default=str) \
        if isinstance(result, dict) else str(result)
    if "contains" in spec and spec["contains"] not in text:
        return False, f"验收不过:不含 {spec['contains']!r}"
    if "equals" in spec and result != spec["equals"] and \
            (not isinstance(result, dict) or
             result.get("result") != spec["equals"]):
        return False, f"验收不过:不等于 {spec['equals']!r}"
    if "regex" in spec and not re.search(spec["regex"], text):
        return False, f"验收不过:不匹配 {spec['regex']}"
    if "min_length" in spec and len(text) < spec["min_length"]:
        return False, f"验收不过:长度 {len(text)} < {spec['min_length']}"
    if spec.get("verified") and (not isinstance(result, dict)
            or result.get("verified") is not True):
        return False, "验收不过:要求 verified=true,实际 " + repr(
            result.get("verified") if isinstance(result, dict)
            else None) + "(未验外部结果不放行)"
    return True, "验收过"


def _run_node(node, artifacts, task_id, pin=None):
    kind = node["kind"]
    if kind == "core":
        import ab_hub
        task = _resolve(node["task"], artifacts)
        r = ab_hub.call(task, _pin=pin)
        if not r.get("ok"):
            return None, r.get("error") or "核拒绝", 1.0, r
        return r, None, float(node.get("cost", 1)), r
    if kind == "tool":
        name = node["tool"]
        fn = _TOOLS.get(name)
        if fn is None:
            return None, (f"工具 {name} 未注册(未导入/未登记),拒绝;"
                          f"已注册:{sorted(_TOOLS) or '无'}"), 0.0, None
        args = _resolve(node.get("args") or {}, artifacts)
        ctx = {"task_id": task_id, "node_id": node["id"],
               "artifacts": {d: artifacts[d]["result"]
                             for d in node.get("depends_on", [])}}
        try:
            r = fn(args, ctx)
        except Exception as e:
            return None, f"工具 {name} 调用失败:{e}", 0.0, None
        if not isinstance(r, dict) or "ok" not in r:
            return None, f"工具 {name} 返回格式不对,须含 ok", 0.0, None
        if not r.get("ok"):
            return None, r.get("error") or "工具拒绝", 1.0, r
        return r, None, float(node.get("cost", 1)), r
    if kind == "model":
        name = node["model"]
        fn = _MODELS.get(name)
        if fn is None:
            return None, (f"模型 {name} 无适配器注册,拒绝代答;"
                          f"已注册:{sorted(_MODELS) or '无'}"), 0.0, None
        prompt = _resolve(node["prompt"], artifacts)
        ctx = {"task_id": task_id, "node_id": node["id"],
               "artifacts": {d: artifacts[d]["result"]
                             for d in node.get("depends_on", [])}}
        try:
            out = fn(name, prompt, ctx)
        except Exception as e:
            return None, f"模型 {name} 调用失败:{e}", 0.0, None
        if not isinstance(out, dict) or "text" not in out:
            return None, f"模型 {name} 返回格式不对,须含 text", 0.0, None
        r = {"ok": True, "text": out["text"], "answer": out["text"],
             "source": f"model:{name}", "verified": None}
        return r, None, float(out.get("cost", node.get("cost", 10))), r
    return None, f"未知节点 kind {kind!r},只认 core/model/tool", 0.0, None


def run_task(spec, checkpoint_path=None):
    """执行任务图。spec: {id, goal, budget:{max_cost,deadline_s}, nodes:[...]}
    返回 {ok, artifacts, coreness, cost, events, error}。
    checkpoint_path 给了就落盘;同路径再跑跳过已验收节点(续跑)。"""
    task_id = spec.get("id", "task")
    nodes = {n["id"]: n for n in spec["nodes"]}
    if len(nodes) != len(spec["nodes"]):
        return {"ok": False, "error": "节点 id 重复"}
    for n in spec["nodes"]:
        for d in n.get("depends_on", []):
            if d not in nodes:
                return {"ok": False, "error": f"节点 {n['id']} 依赖不存在的 {d}"}
    # 拓扑排序,环拒绝
    order, state = [], {}

    def visit(nid, stack):
        if state.get(nid) == 2:
            return True
        if state.get(nid) == 1:
            return False
        state[nid] = 1
        for d in nodes[nid].get("depends_on", []):
            if not visit(d, stack + [nid]):
                return False
        state[nid] = 2
        order.append(nid)
        return True

    for nid in nodes:
        if not visit(nid, []):
            return {"ok": False, "error": "任务图有环,拒绝执行"}
    if "version_snapshot" in spec or "_version_pin" in spec:
        return {"ok": False, "error": "spec 自带版本快照拒绝:"
                "快照只由壳在任务开始时生成,防伪造旧版"}
    artifacts, events = {}, []
    snapshot = None
    if checkpoint_path and os.path.exists(checkpoint_path):
        saved = json.load(open(checkpoint_path, encoding="utf-8"))
        if saved.get("task_id") == task_id:
            artifacts = {k: v for k, v in saved["artifacts"].items()
                         if v.get("accepted")}
            snapshot = saved.get("version_snapshot")
            events.append({"type": "resume",
                           "skipped": sorted(artifacts),
                           "version_snapshot": snapshot})
    if snapshot is None:
        import ab_hub
        ops = []
        for n in spec["nodes"]:
            for att in [n] + list(n.get("fallbacks", [])):
                if att.get("kind") == "core":
                    ops.append((att.get("task") or {}).get("op"))
        snapshot = ab_hub.version_snapshot(
            [o for o in ops if isinstance(o, str)])
        events.append({"type": "version_snapshot",
                       "version_snapshot": snapshot})
    budget = spec.get("budget", {})
    max_cost = float(budget.get("max_cost", float("inf")))
    deadline = time.time() + float(budget.get("deadline_s", 3600))
    spent = sum(a.get("cost", 0) for a in artifacts.values())
    core_ok = model_ok = tool_ok = 0
    for nid in order:
        if nid in artifacts:
            k = artifacts[nid]["kind"]
            if k == "core":
                core_ok += 1
            elif k == "tool":
                tool_ok += 1
            else:
                model_ok += 1
            continue
        node = nodes[nid]
        attempts = [node] + list(node.get("fallbacks", []))
        result = err = None
        cost = 0.0
        producer = None
        for i, att in enumerate(attempts):
            att = dict(att, id=nid,
                       depends_on=node.get("depends_on", []))
            pin = snapshot.get((att.get("task") or {}).get("op")) \
                if att["kind"] == "core" else None
            result, err, cost, _ = _run_node(att, artifacts, task_id,
                                             pin=pin)
            producer = (att["task"].get("op") if att["kind"] == "core"
                        else f"tool:{att.get('tool')}"
                        if att["kind"] == "tool"
                        else f"model:{att.get('model')}")
            if result is not None:
                ok_acc, why = _accept(node.get("accept"), result)
                if ok_acc:
                    err = None
                    break
                err, result = why, None
            if i < len(attempts) - 1:
                events.append({"type": "fallback", "node": nid,
                               "from": producer, "reason": err})
        if result is None:
            events.append({"type": "node_failed", "node": nid,
                           "error": err})
            _save(checkpoint_path, task_id, artifacts, snapshot)
            return {"ok": False, "task_id": task_id, "failed_node": nid,
                    "error": err, "artifacts": artifacts,
                    "events": events, "cost": spent,
                    "version_snapshot": snapshot}
        spent += cost
        if spent > max_cost or time.time() > deadline:
            events.append({"type": "budget_stop", "node": nid,
                           "spent": spent})
            _save(checkpoint_path, task_id, artifacts, snapshot)
            return {"ok": False, "task_id": task_id,
                    "error": f"预算超限:已花 {spent}/上限 {max_cost}"
                             f"或超时,停机上报不欠费续跑",
                    "artifacts": artifacts, "events": events,
                    "cost": spent, "version_snapshot": snapshot}
        artifacts[nid] = {
            "kind": node["kind"], "producer": producer,
            "result": result, "accepted": True, "cost": cost,
            "hash": _hash(result),
            "input_hash": _hash({d: artifacts[d]["hash"]
                                 for d in node.get("depends_on", [])}),
            "core_version": result.get("core_version")
            if isinstance(result, dict) else None,
            "pinned": result.get("pinned")
            if isinstance(result, dict) else None,
            "pinned_version": result.get("pinned_version")
            if isinstance(result, dict) else None,
            "safety_override": result.get("safety_override")
            if isinstance(result, dict) else None,
            "fallback_used": producer != (
                node["task"].get("op") if node["kind"] == "core"
                else f"tool:{node.get('tool')}"
                if node["kind"] == "tool"
                else f"model:{node.get('model')}"),
        }
        if node["kind"] == "core":
            core_ok += 1
        elif node["kind"] == "tool":
            tool_ok += 1
        else:
            model_ok += 1
        events.append({"type": "node_done", "node": nid,
                       "producer": producer, "cost": cost,
                       "core_version": artifacts[nid]["core_version"],
                       "pinned": artifacts[nid]["pinned"],
                       "pinned_version": artifacts[nid]["pinned_version"],
                       "safety_override":
                           artifacts[nid]["safety_override"],
                       "hash": artifacts[nid]["hash"]})
        _save(checkpoint_path, task_id, artifacts, snapshot)
    total = core_ok + model_ok + tool_ok
    return {"ok": True, "task_id": task_id, "artifacts": artifacts,
            "events": events, "cost": spent,
            "version_snapshot": snapshot,
            "coreness": {"core_nodes": core_ok, "model_nodes": model_ok,
                         "tool_nodes": tool_ok,
                         "core_share": round(core_ok / total, 4)
                         if total else None}}


def _save(path, task_id, artifacts, snapshot=None):
    if not path:
        return
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"task_id": task_id, "artifacts": artifacts,
                   "version_snapshot": snapshot}, f,
                  ensure_ascii=False, default=str)
    os.replace(tmp, path)
