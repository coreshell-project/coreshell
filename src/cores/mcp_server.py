#!/usr/bin/env python3
"""核壳 MCP server 适配(协议第14节向外一侧,2026-12-26)。

核库暴露为 MCP 工具:声明由 registry 经 schema_export 生成(与
OpenAI/Anthropic/Gemini 四格式同源,不另写一份),调用一律进
ab_hub.call,验算门/拒绝语义/功劳标注/事件流随每次调用走。
MCP 只搬运声明和调用,信不信、算不算数仍在壳内判定:
域外输入回 isError 结果(ok=false+拒绝理由),不猜不降级。

传输:stdio,每行一条 JSON-RPC 2.0(MCP stdio 口径,不做批处理)。
方法:initialize / ping / tools/list / tools/call;
notifications/* 不回包;未知方法 -32601,畸形行 -32700 且不断连接。

身份边界:caller 只能由启动参数 --caller 定(配 server 的人定),
默认 external(只许无副作用)。arguments 里出现 caller/grants/
profile/op 一律按非法参数拒(-32602)——模型不能在调用里自带
身份给自己提权,同 permissions.py「角色由宿主认证后传入」口径,
这里的宿主就是启动配置。--profile 同理:启动时定,tools/list
声明与中枢分发过滤同口径,声明里没有的工具调不到。

核生命周期(propose/verify/register/deprecate)不经 MCP 暴露:
外部 MCP 只读声明+调用核,增删改走原生协议/CLI 并过权限门
(2026-12-26 生命周期接口定版)。

用法(给 MCP 客户端的配置):
  command: python3, args: [cores/mcp_server.py]
  可选 args 追加 --caller operator / --profile exact
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import ab_hub
import schema_export

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
FORBIDDEN_ARGS = ("op", "caller", "grants", "profile")


class McpServer:
    def __init__(self, caller="external", profile=None):
        self.caller = caller
        self.profile = profile
        self.tools = schema_export.build(profile)
        self.by_name = {t["name"]: t for t in self.tools}

    # ---- JSON-RPC 骨架 ----
    def handle(self, msg):
        """返回响应 dict;通知返回 None(不回包)。"""
        if isinstance(msg, list):
            return self._err(None, -32600,
                             "MCP stdio 不接受 JSON-RPC 批处理数组")
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" \
                or not isinstance(msg.get("method"), str):
            return self._err(msg.get("id") if isinstance(msg, dict)
                             else None, -32600, "不是合法 JSON-RPC 2.0 请求")
        method, mid = msg["method"], msg.get("id")
        params = msg.get("params") or {}
        if not isinstance(params, dict):
            return self._err(mid, -32602, "params 须是对象")
        if mid is None:  # 通知:initialized/cancelled 等,一律不回包
            return None
        handler = {"initialize": self._initialize,
                   "ping": lambda p: {},
                   "tools/list": self._tools_list,
                   "tools/call": self._tools_call}.get(method)
        if handler is None:
            return self._err(mid, -32601, f"未知方法 {method}")
        try:
            result = handler(params)
        except _RpcError as e:
            return self._err(mid, e.code, e.message)
        except Exception as e:  # 壳内异常不带走连接,如实回错
            return self._err(mid, -32603, f"{type(e).__name__}: {e}")
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    @staticmethod
    def _err(mid, code, message):
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": code, "message": message}}

    # ---- 方法 ----
    def _initialize(self, params):
        want = params.get("protocolVersion")
        version = want if want in PROTOCOL_VERSIONS \
            else PROTOCOL_VERSIONS[0]
        return {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "coreshell", "version": "0.1.0"},
            "instructions": (
                "CoreShell exact-execution cores. Out-of-domain input "
                "is refused (isError, ok=false), never guessed. Every "
                "result carries source/credit and, where applicable, "
                "a verified flag from the shell's verification gate; "
                "trust those labels over the raw value."),
        }

    def _tools_list(self, params):
        return {"tools": [{
            "name": t["name"],
            "title": t["op"],
            "description": t["description"],
            "inputSchema": t["parameters"],
            # 现行工具全是无副作用(QUOTE 读文件入口未进声明),
            # 副作用核入库时须按 registry side_effect 改这里
            "annotations": {"readOnlyHint": True,
                            "destructiveHint": False,
                            "idempotentHint": True,
                            "openWorldHint": False},
        } for t in self.tools]}

    def _tools_call(self, params):
        name = params.get("name")
        tool = self.by_name.get(name)
        if tool is None:
            raise _RpcError(-32602, f"未知工具 {name!r};"
                            f"可用 {len(self.tools)} 个,见 tools/list")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            raise _RpcError(-32602, "arguments 须是对象")
        bad = [k for k in args if k in FORBIDDEN_ARGS]
        if bad:
            raise _RpcError(-32602, f"arguments 不许带 {bad}:身份与"
                            "profile 由 server 启动配置定,不由调用方自带")
        props = tool["parameters"]["properties"]
        unknown = [k for k in args if k not in props]
        if unknown:
            raise _RpcError(-32602, f"{name} 不认参数 {unknown};"
                            f"只认 {sorted(props)}")
        missing = [k for k in tool["parameters"]["required"]
                   if k not in args]
        if missing:
            raise _RpcError(-32602, f"{name} 缺必填参数 {missing}")
        task = dict(args, op=tool["op"], caller=self.caller)
        if self.profile:
            task["profile"] = self.profile
        r = ab_hub.call(task)
        return {
            "content": [{"type": "text",
                         "text": json.dumps(r, ensure_ascii=False)}],
            "structuredContent": r,
            "isError": not r.get("ok", False),
        }


class _RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def main():
    ap = argparse.ArgumentParser(description="CoreShell MCP server (stdio)")
    ap.add_argument("--caller", default="external",
                    choices=["owner", "operator", "viewer", "external"],
                    help="调用方角色,由启动配置定,默认 external")
    ap.add_argument("--profile",
                    help="只暴露该 profile 的工具集(见 cores/profiles.py)")
    args = ap.parse_args()
    server = McpServer(caller=args.caller, profile=args.profile)
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError as e:
            resp = McpServer._err(None, -32700, f"JSON 解析失败: {e}")
        else:
            resp = server.handle(msg)
        if resp is not None:
            out.write(json.dumps(resp, ensure_ascii=False) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
