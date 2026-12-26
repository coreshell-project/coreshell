#!/usr/bin/env python3
"""核壳 MCP 转发器(常驻进程旧代码问题的解法,2026-12-26)。

MCP 宿主拉起的 server 是常驻进程:界面关开开关只重建连接,
处理 tools/call 的 Python 进程不换,git pull 的新代码进不了
内存,只能重启整个客户端。本转发器不含任何 CoreShell 逻辑:
- tools/list 每次用子进程现读 schema_export 生成声明;
- tools/call 直接 POST 到本地 HTTP 服务 /coreshell 信封;
改 CoreShell 代码只需重启 HTTP 服务,转发器进程不用动,
宿主不用重启。代价:HTTP 服务须先起(见下),转发器配置
在宿主里要重新信任一次。

身份边界与 mcp_server 同口径:caller/profile 由 HTTP 服务
启动参数定,转发器不自带;arguments 带 caller/grants/
profile/op 协议层 -32602 拒。--profile 只过滤声明生成,
须与 HTTP 服务的 --profile 一致,否则声明与可调集脱节。
生命周期不经 MCP 暴露,同 mcp_server。

用法:
  先起服务: python3 cores/http_ws_binding.py --caller operator
            --port 8766
  MCP 配置: command: python3, args: [cores/mcp_forwarder.py]
  端点环境变量 CORESHELL_ENDPOINT(默认 http://127.0.0.1:8766,
  可带 /coreshell 后缀),token 环境变量 CORESHELL_TOKEN。
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
FORBIDDEN_ARGS = ("op", "caller", "grants", "profile")
DEFAULT_ENDPOINT = "http://127.0.0.1:8766"

_SCHEMA_SNIPPET = (
    "import json,sys;"
    f"sys.path.insert(0,{HERE!r});"
    "import schema_export;"
    "print(json.dumps(schema_export.build(sys.argv[1] or None),"
    "ensure_ascii=False))"
)


class _RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class McpForwarder:
    def __init__(self, endpoint=None, token=None, profile=None):
        self.endpoint = (endpoint or os.environ.get(
            "CORESHELL_ENDPOINT", DEFAULT_ENDPOINT)).rstrip("/")
        if not self.endpoint.endswith("/coreshell"):
            self.endpoint += "/coreshell"
        self.token = token if token is not None else os.environ.get(
            "CORESHELL_TOKEN", "")
        self.profile = profile
        self._seq = 0

    # ---- 声明:子进程现读,不缓存、不 import 壳逻辑 ----
    def _tools(self):
        p = subprocess.run(
            [sys.executable, "-c", _SCHEMA_SNIPPET, self.profile or ""],
            capture_output=True, text=True, timeout=30)
        if p.returncode != 0:
            raise _RpcError(-32603, "schema_export 子进程失败: "
                            + (p.stderr.strip()[-300:] or f"rc={p.returncode}"))
        return json.loads(p.stdout)

    # ---- 调用:POST HTTP 信封,拒绝原样传播 ----
    def _call_http(self, payload):
        self._seq += 1
        body = json.dumps({"v": 1, "id": f"fwd-{self._seq}",
                           "type": "call", "payload": payload},
                          ensure_ascii=False).encode()
        req = urllib.request.Request(
            self.endpoint, data=body, method="POST",
            headers={"Content-Type": "application/json"})
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            # 422 核拒绝 / 400 协议错:body 恒为信封,照读
            try:
                return json.loads(e.read().decode())
            except Exception:
                raise _RpcError(-32603, f"HTTP {e.code},响应不是信封")
        except OSError as e:
            raise _RpcError(
                -32603, f"连不上 CoreShell HTTP 服务 {self.endpoint}: {e};"
                "先起 cores/http_ws_binding.py 再调")

    # ---- JSON-RPC 骨架(与 mcp_server 同口径) ----
    def handle(self, msg):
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
        if mid is None:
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
        except Exception as e:
            return self._err(mid, -32603, f"{type(e).__name__}: {e}")
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    @staticmethod
    def _err(mid, code, message):
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": code, "message": message}}

    def _initialize(self, params):
        want = params.get("protocolVersion")
        version = want if want in PROTOCOL_VERSIONS \
            else PROTOCOL_VERSIONS[0]
        return {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "coreshell", "version": "0.1.0"},
            "instructions": (
                "CoreShell exact-execution cores, forwarded to the "
                "local HTTP service. Out-of-domain input is refused "
                "(isError, ok=false), never guessed. Every result "
                "carries source/credit and, where applicable, a "
                "verified flag from the shell's verification gate; "
                "trust those labels over the raw value."),
        }

    def _tools_list(self, params):
        return {"tools": [{
            "name": t["name"],
            "title": t["op"],
            "description": t["description"],
            "inputSchema": t["parameters"],
            "annotations": {"readOnlyHint": True,
                            "destructiveHint": False,
                            "idempotentHint": True,
                            "openWorldHint": False},
        } for t in self._tools()]}

    def _tools_call(self, params):
        name = params.get("name")
        tools = self._tools()
        tool = next((t for t in tools if t["name"] == name), None)
        if tool is None:
            raise _RpcError(-32602, f"未知工具 {name!r};"
                            f"可用 {len(tools)} 个,见 tools/list")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            raise _RpcError(-32602, "arguments 须是对象")
        bad = [k for k in args if k in FORBIDDEN_ARGS]
        if bad:
            raise _RpcError(-32602, f"arguments 不许带 {bad}:身份与"
                            "profile 由服务启动配置定,不由调用方自带")
        props = tool["parameters"]["properties"]
        unknown = [k for k in args if k not in props]
        if unknown:
            raise _RpcError(-32602, f"{name} 不认参数 {unknown};"
                            f"只认 {sorted(props)}")
        missing = [k for k in tool["parameters"]["required"]
                   if k not in args]
        if missing:
            raise _RpcError(-32602, f"{name} 缺必填参数 {missing}")
        resp = self._call_http(dict(args, op=tool["op"]))
        r = resp.get("result")
        if not isinstance(r, dict):
            err = resp.get("error") or {}
            r = {"ok": False,
                 "error": err.get("message", "HTTP 服务回了无 result 信封"),
                 "error_kind": err.get("kind", "protocol_internal")}
        return {
            "content": [{"type": "text",
                         "text": json.dumps(r, ensure_ascii=False)}],
            "structuredContent": r,
            "isError": not r.get("ok", False),
        }


def main():
    ap = argparse.ArgumentParser(
        description="CoreShell MCP forwarder (stdio -> local HTTP)")
    ap.add_argument("--endpoint",
                    help="HTTP 服务地址,默认 CORESHELL_ENDPOINT 或 "
                         + DEFAULT_ENDPOINT)
    ap.add_argument("--profile",
                    help="只声明该 profile 工具集,须与 HTTP 服务一致")
    args = ap.parse_args()
    server = McpForwarder(endpoint=args.endpoint, profile=args.profile)
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError as e:
            resp = McpForwarder._err(None, -32700, f"JSON 解析失败: {e}")
        else:
            resp = server.handle(msg)
        if resp is not None:
            out.write(json.dumps(resp, ensure_ascii=False) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
