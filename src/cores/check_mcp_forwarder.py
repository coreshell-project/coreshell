#!/usr/bin/env python3
"""MCP 转发器契约检查:真起 HTTP 服务 + 转发器子进程,不 mock。

口径:tools/list 子进程现读与 schema_export 同源 39 个;
tools/call 经 HTTP 信封转发 CALC 精确 verified;域外拒绝
isError 原样传播;身份自带协议层 -32602;服务没起时
-32603 明说连不上,不假装成功。
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import schema_export

PASS = []


def check(name, cond, detail=""):
    PASS.append(cond)
    print(("PASS " if cond else "FAIL ") + name
          + (f"  {detail}" if detail and not cond else ""))


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Client:
    def __init__(self, env):
        self.p = subprocess.Popen(
            [sys.executable, os.path.join(HERE, "mcp_forwarder.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, env=env)
        self.n = 0

    def rpc(self, method, params=None):
        self.n += 1
        self.p.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "id": self.n, "method": method,
             "params": params or {}}) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=10)


def main():
    port = free_port()
    token = "check-token"
    svc_env = dict(os.environ, CORESHELL_TOKEN=token)
    svc = subprocess.Popen(
        [sys.executable, os.path.join(HERE, "http_ws_binding.py"),
         "--caller", "operator", "--port", str(port)],
        env=svc_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/health",
                    headers={"Authorization": f"Bearer {token}"})
                urllib.request.urlopen(req, timeout=2).read()
                break
            except OSError:
                time.sleep(0.1)
        env = dict(os.environ,
                   CORESHELL_ENDPOINT=f"http://127.0.0.1:{port}",
                   CORESHELL_TOKEN=token)
        c = Client(env)
        r = c.rpc("initialize", {"protocolVersion": "2025-03-26"})
        check("initialize 回显支持版本",
              r["result"]["protocolVersion"] == "2025-03-26")
        check("ping 正常", c.rpc("ping").get("result") == {})
        tools = c.rpc("tools/list")["result"]["tools"]
        expect = schema_export.build()
        check("tools/list 现读同源 39 个",
              len(tools) == 39
              and [t["name"] for t in tools]
              == [t["name"] for t in expect],
              f"{len(tools)} vs {len(expect)}")
        r = c.rpc("tools/call", {"name": "coreshell_calc",
                                 "arguments": {"expr": "3+4*5"}})["result"]
        sc = r["structuredContent"]
        check("CALC 经 HTTP 转发 23 verified",
              r["isError"] is False and sc.get("value") == 23
              and sc.get("verified") is True, str(sc))
        check("caller 由 HTTP 服务启动参数定 operator",
              sc.get("caller_role") == "operator", str(sc))
        r = c.rpc("tools/call",
                  {"name": "coreshell_calc",
                   "arguments": {"expr": "小明买了3个苹果"}})["result"]
        check("域外拒绝 isError 原样传播",
              r["isError"] is True
              and r["structuredContent"].get("ok") is False,
              str(r["structuredContent"]))
        r = c.rpc("tools/call", {"name": "coreshell_calc",
                                 "arguments": {"expr": "1+1",
                                               "caller": "owner"}})
        check("arguments 自带 caller 协议层拦 -32602",
              r.get("error", {}).get("code") == -32602, str(r))
        r = c.rpc("tools/call", {"name": "coreshell_nope",
                                 "arguments": {}})
        check("未知工具 -32602",
              r.get("error", {}).get("code") == -32602)
        c.close()

        # 服务没起:明说连不上,不假装
        dead = dict(os.environ,
                    CORESHELL_ENDPOINT=f"http://127.0.0.1:{free_port()}")
        dead.pop("CORESHELL_TOKEN", None)
        c2 = Client(dead)
        r = c2.rpc("tools/call", {"name": "coreshell_calc",
                                  "arguments": {"expr": "1+1"}})
        check("HTTP 服务没起 -32603 明说连不上",
              r.get("error", {}).get("code") == -32603
              and "连不上" in r["error"]["message"], str(r))
        c2.close()
    finally:
        svc.terminate()
        svc.wait(timeout=10)
    print(f"\n{sum(PASS)}/{len(PASS)} passed")
    sys.exit(0 if all(PASS) else 1)


if __name__ == "__main__":
    main()
