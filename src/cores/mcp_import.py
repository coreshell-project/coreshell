#!/usr/bin/env python3
"""外部 MCP 工具导入为工具层核(协议第14节向内一侧,2026-12-26)。

向外一侧 mcp_server.py 把核库暴露给 MCP 客户端;本件反过来:
连一个外部 MCP server(stdio JSON-RPC),把它的 tools/list 声明
登记成工具层核,进任务图(kind="tool")。MCP 只搬运,壳内判定
不变,三条不裸信:

1. 副作用等级必须声明:导入时逐工具给 side_effects 映射,或
   认 server 自报 annotations(readOnlyHint->read,
   destructiveHint->irreversible_write,两者皆无且非只读->
   reversible_write),来源标 side_effect_basis;两者都没有的
   工具拒绝导入,不猜。调用前过 permissions.check(caller,
   grants, level),身份由宿主传 call(),不进工具 arguments。
2. 参数按声明 inputSchema 校验:必填、未声明参数、原始类型、
   enum;声明里带 caller/grants/profile/op 属性的工具拒绝
   导入(身份偷渡面在登记时就关掉)。op 名 MCP_<server>_<tool>
   与现行 registry 54 核及已导入工具撞名拒绝。
3. 返回过验算包装:导入时可给 verifiers[tool]=fn(result,args)
   ->(ok,note) 或 accept 规格(contains/regex/equals/
   min_length/fields{字段:类型名});过了 verified=True,功劳
   仍标外部工具+验算包装,不冒充核内验算。没给验算的
   verified=None、trust=unverified_external,任务图 accept
   {"verified":true} 会拦下,不静默升级可信度。

结果统一形状:{ok, op, tool, server, result(structuredContent
优先,否则 content 文本拼接), content, verified, source=
"tool:mcp:<server>/<tool>", credit, side_effect, error?}。
isError=true 或 JSON-RPC error -> ok=false 原样带理由。

传输只做 stdio 子进程(命令为参数数组,不走 shell);真实外部
server 未实连时如实标注,自检拿自家 mcp_server 回环验通。
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import permissions

FORBIDDEN_PROPS = ("op", "caller", "grants", "profile")
_NAME = re.compile(r"^[A-Za-z0-9_.\-]+$")
_TYPES = {"string": str, "number": (int, float), "integer": int,
          "boolean": bool, "array": list, "object": dict}


def _registry_ops():
    try:
        reg = json.load(open(os.path.join(HERE, "registry.json"),
                             encoding="utf-8"))
        cores = reg.get("cores") or reg.get("ops") or []
        if isinstance(cores, dict):
            return set(cores)
        return {c.get("op") or c.get("name") for c in cores}
    except Exception:
        return set()


class McpStdioClient:
    """最小 MCP stdio 客户端:initialize/tools/list/tools/call。"""

    def __init__(self, command, env=None):
        if not isinstance(command, (list, tuple)) or not command:
            raise ValueError("command 须是非空参数数组,不走 shell")
        self.proc = subprocess.Popen(
            list(command), stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, env=env)
        self._id = 0
        self.server_info = None

    def _rpc(self, method, params=None):
        self._id += 1
        mid = self._id
        self.proc.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "id": mid, "method": method,
             "params": params or {}}, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise ConnectionError(
                    f"MCP server 在 {method} 时关闭了 stdio")
            msg = json.loads(line)
            if msg.get("id") != mid:
                continue  # server 通知/日志,不当响应
            if "error" in msg:
                e = msg["error"]
                raise _ToolError(f"JSON-RPC {e.get('code')}: "
                                 f"{e.get('message')}")
            return msg.get("result") or {}

    def initialize(self):
        r = self._rpc("initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "coreshell-import",
                           "version": "0.1.0"}})
        self.server_info = r.get("serverInfo")
        self.proc.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}
        ) + "\n")
        self.proc.stdin.flush()
        return r

    def list_tools(self):
        return self._rpc("tools/list").get("tools") or []

    def call_tool(self, name, arguments):
        return self._rpc("tools/call",
                         {"name": name, "arguments": arguments})

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


class _ToolError(Exception):
    pass


def _side_effect(tool, explicit):
    name = tool["name"]
    if explicit and name in explicit:
        level = explicit[name]
        if level not in permissions.LEVELS:
            raise ValueError(f"{name} side_effect {level!r} 不认,只认 "
                             + "/".join(permissions.LEVELS))
        return level, "importer_declared"
    ann = tool.get("annotations") or {}
    if ann.get("readOnlyHint") is True:
        return "read", "server_annotations"
    if ann.get("destructiveHint") is True:
        return "irreversible_write", "server_annotations"
    if ann:
        return "reversible_write", "server_annotations"
    raise ValueError(f"{name} 未声明副作用等级(无 annotations、"
                     "导入也未给 side_effects),拒绝导入不猜")


def _validate_decl(tool):
    name = tool.get("name")
    if not isinstance(name, str) or not _NAME.match(name):
        raise ValueError(f"工具名不合法: {name!r}")
    schema = tool.get("inputSchema") or {}
    if schema.get("type", "object") != "object":
        raise ValueError(f"{name} inputSchema.type 须 object")
    props = schema.get("properties") or {}
    if not isinstance(props, dict):
        raise ValueError(f"{name} inputSchema.properties 须对象")
    bad = [p for p in props if p in FORBIDDEN_PROPS]
    if bad:
        raise ValueError(f"{name} 声明含身份参数 {bad},拒绝导入:"
                         "身份由宿主定,不进工具 arguments")
    req = schema.get("required") or []
    unknown = [r for r in req if r not in props]
    if unknown:
        raise ValueError(f"{name} required 含未声明参数 {unknown}")
    return schema


def _check_args(tool_name, schema, args):
    if not isinstance(args, dict):
        return "arguments 须是对象"
    props = schema.get("properties") or {}
    bad = [k for k in args if k in FORBIDDEN_PROPS]
    if bad:
        return f"arguments 不许带 {bad}:身份由宿主传,不自带提权"
    unknown = [k for k in args if k not in props]
    if unknown:
        return f"{tool_name} 不认参数 {unknown};只认 {sorted(props)}"
    missing = [k for k in (schema.get("required") or [])
               if k not in args]
    if missing:
        return f"{tool_name} 缺必填参数 {missing}"
    for k, v in args.items():
        spec = props.get(k) or {}
        t = spec.get("type")
        if t in _TYPES:
            if t == "integer" and isinstance(v, bool):
                return f"参数 {k} 须 integer"
            if t == "number" and isinstance(v, bool):
                return f"参数 {k} 须 number"
            if not isinstance(v, _TYPES[t]):
                return f"参数 {k} 须 {t},收到 {type(v).__name__}"
        if "enum" in spec and v not in spec["enum"]:
            return f"参数 {k}={v!r} 不在 enum {spec['enum']}"
    return None


def _verify(spec, result, args):
    """验算包装。返回 (verified True/False/None, note)。"""
    if spec is None:
        return None, "未给验算包装,外部结果未验,不升级可信度"
    if callable(spec):
        ok, note = spec(result, args)
        return bool(ok), str(note)
    text = result if isinstance(result, str) else json.dumps(
        result, ensure_ascii=False, default=str)
    if "contains" in spec and spec["contains"] not in text:
        return False, f"验算不过:不含 {spec['contains']!r}"
    if "regex" in spec and not re.search(spec["regex"], text):
        return False, f"验算不过:不匹配 {spec['regex']}"
    if "equals" in spec and result != spec["equals"]:
        return False, "验算不过:与期望值不等"
    if "min_length" in spec and len(text) < spec["min_length"]:
        return False, f"验算不过:长度 {len(text)} 过短"
    for field, tname in (spec.get("fields") or {}).items():
        if not isinstance(result, dict) or field not in result:
            return False, f"验算不过:缺字段 {field}"
        if tname in _TYPES and not isinstance(result[field],
                                              _TYPES[tname]):
            return False, f"验算不过:字段 {field} 须 {tname}"
    return True, "验算包装过(外部工具产出,包装判定,非核内验算)"


class ToolCore:
    """一个导入的外部 MCP 工具,登记形态同工具层核。"""

    def __init__(self, server, tool, transport, side_effect,
                 basis, verifier=None):
        self.server, self.tool = server, tool["name"]
        self.op = "MCP_" + re.sub(
            r"[^A-Z0-9]+", "_",
            f"{server}_{self.tool}".upper()).strip("_")
        self.schema = tool.get("inputSchema") or {}
        self.description = tool.get("description", "")
        self.side_effect, self.side_effect_basis = side_effect, basis
        self.transport, self.verifier = transport, verifier

    def registration(self):
        return {"op": self.op, "type": "tool_layer",
                "provenance": "mcp_import", "server": self.server,
                "tool": self.tool, "description": self.description,
                "input_schema": self.schema,
                "side_effect": self.side_effect,
                "side_effect_basis": self.side_effect_basis,
                "verified_by": ("wrapper" if self.verifier
                                else None),
                "credit": "外部 MCP 工具,非基因组/非代码核"}

    def call(self, args=None, caller=None, grants=None):
        args = args or {}
        base = {"op": self.op, "tool": self.tool,
                "server": self.server,
                "source": f"tool:mcp:{self.server}/{self.tool}",
                "credit": "外部 MCP 工具产出"
                          + ("+验算包装判定" if self.verifier
                             else ",未验"),
                "side_effect": self.side_effect}
        err = _check_args(self.tool, self.schema, args)
        if err:
            return dict(base, ok=False, error=err, verified=None)
        allowed, why, _ = permissions.check(
            caller, grants, self.side_effect)
        if not allowed:
            return dict(base, ok=False, verified=None,
                        error=f"权限门拦下,未调用外部工具:{why}")
        try:
            raw = self.transport(self.tool, args)
        except Exception as e:
            return dict(base, ok=False, verified=None,
                        error=f"外部 MCP 工具调用失败:{e}")
        content = raw.get("content") or []
        text = "".join(c.get("text", "") for c in content
                       if isinstance(c, dict)
                       and c.get("type") == "text")
        result = raw.get("structuredContent", text)
        if raw.get("isError"):
            return dict(base, ok=False, result=result,
                        content=content, verified=None,
                        error=f"外部工具报 isError:{text[:300]}")
        verified, note = _verify(self.verifier, result, args)
        out = dict(base, ok=verified is not False, result=result,
                   content=content, verified=verified,
                   verify_note=note,
                   trust=("wrapper_verified" if verified
                          else "unverified_external"))
        if verified is False:
            out["error"] = note
        return out


def import_tools(server, declarations, transport, side_effects=None,
                 verifiers=None, only=None, existing_ops=None):
    """把 tools/list 声明登记为 ToolCore 列表。任一声明不合格
    整批拒绝(登记不半套),理由点名工具。transport(name,args)
    -> MCP tools/call 结果 dict。"""
    taken = set(existing_ops if existing_ops is not None
                else _registry_ops())
    cores = []
    for tool in declarations:
        if only is not None and tool.get("name") not in only:
            continue
        schema = _validate_decl(tool)
        level, basis = _side_effect(tool, side_effects)
        core = ToolCore(server, tool, transport, level, basis,
                        (verifiers or {}).get(tool["name"]))
        if core.op in taken:
            raise ValueError(f"{core.op} 与已登记核/工具撞名,拒绝导入")
        taken.add(core.op)
        cores.append(core)
    if only is not None:
        got = {c.tool for c in cores}
        missing = [n for n in only if n not in got]
        if missing:
            raise ValueError(f"server {server} 无工具 {missing},"
                             "拒绝按不存在的声明导入")
    return cores


def connect_and_import(server, command, side_effects=None,
                       verifiers=None, only=None):
    """起 stdio MCP server,握手后导入;返回 (client, [ToolCore])。
    client 由调用方 close()。"""
    client = McpStdioClient(command)
    try:
        client.initialize()
        cores = import_tools(server, client.list_tools(),
                             client.call_tool, side_effects,
                             verifiers, only)
    except Exception:
        client.close()
        raise
    return client, cores


def register_into_task_graph(cores, caller=None, grants=None):
    """把导入工具挂进任务图 kind="tool";身份在登记时由宿主定,
    节点 args 里带 caller/grants 会被参数校验拦。"""
    import task_graph
    for core in cores:
        def fn(args, ctx, _c=core):
            return _c.call(args, caller=caller, grants=grants)
        task_graph.register_tool(core.op, fn)
    return [c.op for c in cores]
