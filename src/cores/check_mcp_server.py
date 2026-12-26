#!/usr/bin/env python3
"""MCP server 契约检查:子进程 stdio 说真 JSON-RPC,不 mock。

口径:声明与 schema_export 同源(数量/必填逐项对),调用结果与
进程内 ab_hub.call 同任务关键字段一致(trust_belief 计数随事件
流增长,剔除后比),拒绝走 isError、协议错走 error code,
身份提权(arguments 带 caller)在协议层就拦。
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import schema_export

PASS = []


def check(name, cond, detail=""):
    PASS.append(cond)
    print(("PASS " if cond else "FAIL ") + name
          + (f"  {detail}" if detail and not cond else ""))


class Client:
    def __init__(self, *args):
        self.p = subprocess.Popen(
            [sys.executable, os.path.join(HERE, "mcp_server.py"), *args],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.n = 0

    def send_raw(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()

    def rpc(self, method, params=None):
        self.n += 1
        self.send_raw(json.dumps({"jsonrpc": "2.0", "id": self.n,
                                  "method": method,
                                  "params": params or {}}))
        return json.loads(self.p.stdout.readline())

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=10)


def main():
    c = Client()
    r = c.rpc("initialize", {"protocolVersion": "2025-03-26",
                             "capabilities": {},
                             "clientInfo": {"name": "check",
                                            "version": "0"}})
    res = r.get("result", {})
    check("initialize 回显客户端支持的版本",
          res.get("protocolVersion") == "2025-03-26", str(r))
    check("initialize 声明 tools 能力与 serverInfo",
          "tools" in res.get("capabilities", {})
          and res.get("serverInfo", {}).get("name") == "coreshell")
    r = c.rpc("initialize", {"protocolVersion": "1999-01-01"})
    check("initialize 未知版本回最新支持版",
          r["result"]["protocolVersion"] == "2025-06-18")
    # 通知不回包:紧跟的 ping 必须是下一条响应
    c.send_raw(json.dumps({"jsonrpc": "2.0",
                           "method": "notifications/initialized"}))
    r = c.rpc("ping")
    check("通知不回包,ping 正常", r.get("result") == {})

    tools = c.rpc("tools/list")["result"]["tools"]
    expect = schema_export.build()
    check("tools/list 与 schema_export 同源同数",
          [t["name"] for t in tools] == [t["name"] for t in expect],
          f"{len(tools)} vs {len(expect)}")
    binadd = next(t for t in tools if t["name"] == "coreshell_binadd")
    check("binadd inputSchema 必填 a_bits/b_bits 且只读标注",
          binadd["inputSchema"]["required"] == ["a_bits", "b_bits"]
          and binadd["annotations"]["readOnlyHint"] is True)
    check("声明里无 caller/grants 参数(身份不进工具面)",
          all("caller" not in t["inputSchema"]["properties"]
              and "grants" not in t["inputSchema"]["properties"]
              for t in tools))

    r = c.rpc("tools/call", {"name": "coreshell_binadd",
                             "arguments": {"a_bits": [1, 1, 1],
                                           "b_bits": [1]}})["result"]
    sc = r["structuredContent"]
    check("BINADD 7+1 经 MCP 精确且验算门 verified",
          r["isError"] is False and sc["sum_bits"] == [0, 0, 0]
          and sc["carry_out"] == 1 and sc["verified"] is True
          and sc["source"] == "compiled_core", str(sc))
    check("content 文本与 structuredContent 同一份结果",
          json.loads(r["content"][0]["text"]) == sc)
    check("默认 caller=external 落进结果,不冒充 owner",
          sc.get("caller_role") == "external")

    import ab_hub
    direct = ab_hub.call({"op": "BINADD", "a_bits": [1, 1, 1],
                          "b_bits": [1], "caller": "external"})
    keys = ("ok", "sum_bits", "carry_out", "verified", "source",
            "credit", "caller_role")
    check("MCP 结果与进程内 ab_hub.call 关键字段一致",
          all(sc[k] == direct[k] for k in keys))

    r = c.rpc("tools/call", {"name": "coreshell_copy",
                             "arguments": {"values": [0.2, 0.9, 0.4],
                                           "core": "code"}})["result"]
    check("COPY 代码核经 MCP 精确",
          r["isError"] is False
          and r["structuredContent"].get("result") == [0.2, 0.9, 0.4],
          str(r["structuredContent"]))

    r = c.rpc("tools/call", {"name": "coreshell_binadd",
                             "arguments": {"a_bits": [2],
                                           "b_bits": [1]}})["result"]
    check("域外输入 isError 拒绝不猜",
          r["isError"] is True
          and r["structuredContent"]["ok"] is False)

    r = c.rpc("tools/call", {"name": "coreshell_nope", "arguments": {}})
    check("未知工具 -32602", r.get("error", {}).get("code") == -32602)
    r = c.rpc("tools/call", {"name": "coreshell_binadd",
                             "arguments": {"a_bits": [1], "b_bits": [1],
                                           "caller": "owner"}})
    check("arguments 自带 caller 提权被协议层拦 -32602",
          r.get("error", {}).get("code") == -32602, str(r))
    r = c.rpc("tools/call", {"name": "coreshell_quote",
                             "arguments": {"source": "x", "anchor": "x",
                                           "source_file": "ROADMAP.md"}})
    check("未声明参数 source_file 不许偷渡 -32602",
          r.get("error", {}).get("code") == -32602)
    r = c.rpc("tools/call", {"name": "coreshell_binadd",
                             "arguments": {"a_bits": [1]}})
    check("缺必填参数 -32602", r.get("error", {}).get("code") == -32602)
    r = c.rpc("resources/list")
    check("未实现方法 -32601", r.get("error", {}).get("code") == -32601)
    c.send_raw("[1,2]")
    r = json.loads(c.p.stdout.readline())
    check("批处理数组 -32600", r.get("error", {}).get("code") == -32600)
    c.send_raw("{not json")
    r = json.loads(c.p.stdout.readline())
    check("畸形行 -32700 且 id 为 null",
          r.get("error", {}).get("code") == -32700 and r.get("id") is None)
    r = c.rpc("ping")
    check("畸形行后连接不断", r.get("result") == {})
    c.close()

    c2 = Client("--profile", "exact")
    names = [t["name"] for t in
             c2.rpc("tools/list")["result"]["tools"]]
    check("--profile exact 只声明 exact 工具集",
          names == [t["name"] for t in schema_export.build("exact")])
    r = c2.rpc("tools/call", {"name": "coreshell_block_judge",
                              "arguments": {}})
    check("profile 外工具调不到(未知工具 -32602)",
          r.get("error", {}).get("code") == -32602)
    c2.close()

    print(f"\n{sum(PASS)}/{len(PASS)} passed")
    sys.exit(0 if all(PASS) else 1)


if __name__ == "__main__":
    main()
