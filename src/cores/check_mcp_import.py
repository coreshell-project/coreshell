#!/usr/bin/env python3
"""MCP 工具导入自检:自家 mcp_server 作外部 server 回环真连。

验:声明导入+副作用分级来源、权限门在调用前拦、参数校验、
验算包装过/不过/没给三态、isError 传播、身份参数声明拒导入、
无副作用声明拒导入、撞名拒、任务图 tool 节点+coreness 单记、
accept verified=true 拦未验外部结果。
口径:回环验通导入面,真实第三方 MCP server 未实连。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import mcp_import
import task_graph

n = 0


def ok(cond, label):
    global n
    assert cond, label
    n += 1


# --- 声明层拒绝(合成声明,不连 server) ---
def fake_transport(name, args):
    return {"content": [{"type": "text", "text": "x"}],
            "isError": False}


for decl, why in [
    ({"name": "t1", "inputSchema": {"type": "object", "properties":
      {"caller": {"type": "string"}}}}, "身份参数"),
    ({"name": "t2", "inputSchema": {"type": "object",
      "properties": {}}}, "未声明副作用"),
    ({"name": "bad name!", "annotations": {"readOnlyHint": True},
      "inputSchema": {"type": "object", "properties": {}}},
     "工具名"),
]:
    try:
        mcp_import.import_tools("ext", [decl], fake_transport,
                                side_effects={"t1": "read"})
        ok(False, f"应拒导入:{why}")
    except ValueError as e:
        ok(why in str(e), f"拒导入理由点名 {why}:{e}")

# 撞名:op 与现行 registry 核同名
try:
    mcp_import.import_tools(
        "coreshell", [{"name": "calc",
                       "annotations": {"readOnlyHint": True},
                       "inputSchema": {"type": "object",
                                       "properties": {}}}],
        fake_transport, existing_ops={"MCP_CORESHELL_CALC"})
    ok(False, "撞名应拒")
except ValueError as e:
    ok("撞名" in str(e), "撞名拒导入")

# 显式副作用映射优先于 annotations,来源标 importer_declared
cores = mcp_import.import_tools(
    "ext", [{"name": "wipe", "annotations": {"readOnlyHint": True},
             "inputSchema": {"type": "object", "properties": {}}}],
    fake_transport, side_effects={"wipe": "irreversible_write"})
ok(cores[0].side_effect == "irreversible_write"
   and cores[0].side_effect_basis == "importer_declared",
   "显式映射压过 server 自报")
r = cores[0].call({}, caller="operator")
ok(not r["ok"] and "权限门" in r["error"], "不可逆写 operator 拦")
r = cores[0].call({}, caller="owner")
ok(not r["ok"] and "grants" in r["error"],
   "不可逆写 owner 无 grants 拦")
r = cores[0].call({}, caller="owner",
                  grants=["irreversible_write"])
ok(r["ok"] and r["verified"] is None
   and r["trust"] == "unverified_external",
   "授权后放行,没验算包装 verified=None 不升级")

# --- 回环真连自家 mcp_server ---
client, cores = mcp_import.connect_and_import(
    "loopback",
    [sys.executable, os.path.join(HERE, "mcp_server.py"),
     "--caller", "operator"],
    only=["coreshell_calc", "coreshell_copy"],
    verifiers={"coreshell_calc": {"fields": {"value": "number",
                                             "ok": "boolean"}}})
try:
    by = {c.tool: c for c in cores}
    calc, copy = by["coreshell_calc"], by["coreshell_copy"]
    ok(calc.op == "MCP_LOOPBACK_CORESHELL_CALC", "op 命名")
    ok(calc.side_effect == "read"
       and calc.side_effect_basis == "server_annotations",
       "readOnlyHint -> read,来源标注")
    reg = calc.registration()
    ok(reg["type"] == "tool_layer"
       and reg["provenance"] == "mcp_import"
       and "非基因组" in reg["credit"], "登记形态+功劳标注")

    r = calc.call({"expr": "6*7"}, caller="operator")
    ok(r["ok"] and r["result"]["value"] == 42
       and r["verified"] is True
       and r["source"] == "tool:mcp:loopback/coreshell_calc",
       f"回环调用+验算包装过:{r}")
    r = calc.call({"expr": "6*7"}, caller="viewer")
    ok(not r["ok"] and "权限门" in r["error"],
       "viewer 天花板 none,read 工具调用前拦")
    r = calc.call({"expr": "6*7", "caller": "owner"},
                  caller="operator")
    ok(not r["ok"] and "不许带" in r["error"],
       "arguments 自带身份拦")
    r = calc.call({"expr": 42}, caller="operator")
    ok(not r["ok"] and "须 string" in r["error"], "参数类型校验")
    r = calc.call({"nope": "x"}, caller="operator")
    ok(not r["ok"] and "不认参数" in r["error"], "未声明参数拦")
    r = calc.call({}, caller="operator")
    ok(not r["ok"] and "缺必填" in r["error"], "缺必填拦")
    # 域外:isError 传播,不冒充成功
    r = calc.call({"expr": "1/0"}, caller="operator")
    ok(not r["ok"] and "isError" in r["error"],
       f"外部 isError 传播:{r.get('error')}")
    # 没给验算包装的 copy:结果对也只是未验
    r = copy.call({"values": [1, 2, 3]}, caller="operator")
    ok(r["ok"] and r["verified"] is None
       and r["trust"] == "unverified_external",
       f"无包装 verified=None:{r}")

    # --- 任务图 tool 节点 ---
    mcp_import.register_into_task_graph(cores, caller="operator")
    spec = {"id": "mcp-import-1", "nodes": [
        {"id": "c1", "kind": "core",
         "task": {"op": "CALC", "expr": "20+22"}},
        {"id": "t1", "kind": "tool", "tool": calc.op,
         "args": {"expr": "6*7"}, "depends_on": ["c1"],
         "accept": {"verified": True}},
    ]}
    r = task_graph.run_task(spec)
    ok(r["ok"] and r["coreness"] == {"core_nodes": 1,
                                     "model_nodes": 0,
                                     "tool_nodes": 1,
                                     "core_share": 0.5},
       f"任务图 tool 节点 coreness 单记:{r.get('coreness')}")
    ok(r["artifacts"]["t1"]["producer"]
       == f"tool:{calc.op}", "工件 producer 标 tool")
    # 未验外部结果过不了 verified 验收门
    spec2 = {"id": "mcp-import-2", "nodes": [
        {"id": "t1", "kind": "tool", "tool": copy.op,
         "args": {"values": [1, 2]}, "accept": {"verified": True}}]}
    r = task_graph.run_task(spec2)
    ok(not r["ok"] and "verified" in r["error"],
       "未验外部结果被 verified 验收门拦")
    # 未注册工具拒绝不代答
    r = task_graph.run_task({"id": "mcp-import-3", "nodes": [
        {"id": "t1", "kind": "tool", "tool": "MCP_NOPE_X",
         "args": {}}]})
    ok(not r["ok"] and "未注册" in r["error"], "未注册工具拒")
finally:
    client.close()

print(f"mcp_import OK: {n}/{n} 声明拒导入/副作用分级/权限门/"
      "参数校验/验算三态/isError/任务图 tool 节点全过"
      "(回环自家 server,真实第三方未实连)")
