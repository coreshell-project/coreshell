#!/usr/bin/env python3
"""三面等价契约测试(协议第15节待补项):同一套单核调用用例在
原生协议(native_protocol.py 子进程)、MCP(mcp_server.py 子进程)、
宿主适配层(adapter_stdio.py 子进程)三面各跑一遍,归一化后
结果逐字一致才算三面等价。归一化只剔 trust_belief(事件流后验
计数,三面先后跑必然增长,同 check_adapter_contract 口径)。

身份对齐:原生/MCP 以 --caller operator 启动、payload 不带身份;
适配层无启动身份、由宿主在 task 里写 caller=operator。三面最终
进 ab_hub.call 的 task 相同,比的是信封/搬运有没有改语义。

已知不对称(单独断言,不冒充等价):
- 身份来源:适配层信任宿主自报 caller(它不认证,协议第9节),
  原生/MCP 身份只由启动参数定,payload/arguments 自报提权被拒。
- program/code mode:原生与适配层有,MCP 工具面没有对应工具。
- 未知 op:原生/适配层回 ok=false 结果,MCP 在协议层回 -32602
  (未知工具),三面都拒但拒绝层级不同。
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import schema_export

TOOL_BY_OP = {t["op"]: t["name"] for t in schema_export.build()}

# (名称, op, 参数) —— 参数只用 MCP 声明里有的键,三面同参
CASES = [
    ("代码核CALC", "CALC", {"expr": "3+4*2"}),
    ("编译核BINADD", "BINADD", {"a_bits": [1, 1, 0, 1], "b_bits": [0, 1, 1]}),
    ("编译核域外拒", "BINADD", {"a_bits": [2], "b_bits": [1]}),
    ("COPY默认路", "COPY", {"values": [0.2, 0.9, 0.4]}),
    ("COPY代码路", "COPY", {"values": [0.2, 0.9, 0.4], "core": "code"}),
    ("查表EN_PAST_WORD", "EN_PAST_WORD", {"word": "go"}),
    ("ASK答过去式", "ASK", {"q": "go的过去式"}),
    ("ASK域外不代答", "ASK", {"q": "写一首诗"}),
    ("排序SORT", "SORT", {"values": [3, 1, 4, 1, 5, 9]}),
    ("引用QUOTE", "QUOTE", {"source": "abc核壳xyz", "anchor": "核壳"}),
    ("CALC除零拒", "CALC", {"expr": "1/0"}),
    ("进制BASE", "BASE", {"value": 255, "to_base": 16}),
]


def norm(x):
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items() if k != "trust_belief"}
    if isinstance(x, list):
        return [norm(v) for v in x]
    return x


class Proc:
    def __init__(self, script, *args):
        self.p = subprocess.Popen(
            [sys.executable, os.path.join(HERE, script), *args],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            cwd=os.path.dirname(HERE))

    def rpc(self, req):
        self.p.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError(f"{req} 无回包,子进程已退出")
        return json.loads(line)

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=30)


def main():
    fails = []

    def check(name, cond, detail=""):
        print(("PASS " if cond else "FAIL ") + name)
        if not cond:
            fails.append(name)
            if detail:
                print("  " + detail[:600])

    native = Proc("native_protocol.py", "--caller", "operator")
    mcp = Proc("mcp_server.py", "--caller", "operator")
    adapter = Proc("adapter_stdio.py")
    try:
        # MCP 先 initialize(真客户端口径)
        r = mcp.rpc({"jsonrpc": "2.0", "id": 0, "method": "initialize",
                     "params": {"protocolVersion": "2025-06-18"}})
        check("MCP initialize", r.get("result", {}).get(
            "protocolVersion") == "2025-06-18", json.dumps(r)[:300])

        for i, (name, op, args) in enumerate(CASES, 1):
            rn = native.rpc({"v": 1, "id": i, "type": "call",
                             "payload": dict(args, op=op)})
            rm = mcp.rpc({"jsonrpc": "2.0", "id": i, "method": "tools/call",
                          "params": {"name": TOOL_BY_OP[op],
                                     "arguments": args}})
            ra = adapter.rpc({"task": dict(args, op=op, caller="operator")})

            res_n = rn.get("result")
            res_m = rm.get("result", {}).get("structuredContent")
            ok = norm(res_n) == norm(res_m) == norm(ra)
            # 信封层语义:原生 ok/meta、MCP isError/content 双份同源
            ok = ok and rn.get("ok") == bool(ra.get("ok"))
            ok = ok and rm["result"].get("isError") == (not ra.get("ok"))
            ok = ok and json.loads(
                rm["result"]["content"][0]["text"]) == res_m
            meta = rn.get("meta", {})
            ok = ok and all(res_n.get(k) == v for k, v in meta.items())
            check(f"三面等价 {name}", ok,
                  f"native={json.dumps(norm(res_n), ensure_ascii=False)[:200]} "
                  f"mcp={json.dumps(norm(res_m), ensure_ascii=False)[:200]} "
                  f"adapter={json.dumps(norm(ra), ensure_ascii=False)[:200]}")

        # ---- 已知不对称,逐项断言现状 ----
        # 身份:原生 payload 自报 owner 拒;MCP arguments 自报拒;
        # 适配层转发宿主自报(不认证)——三面口径不同,如实钉住。
        rn = native.rpc({"v": 1, "id": 90, "type": "call", "payload": {
            "op": "CALC", "expr": "1+1", "caller": "owner"}})
        check("不对称 原生自报身份拒",
              rn.get("error", {}).get("kind") == "protocol_privilege",
              json.dumps(rn, ensure_ascii=False)[:300])
        rm = mcp.rpc({"jsonrpc": "2.0", "id": 90, "method": "tools/call",
                      "params": {"name": TOOL_BY_OP["CALC"], "arguments": {
                          "expr": "1+1", "caller": "owner"}}})
        check("不对称 MCP自报身份拒",
              rm.get("error", {}).get("code") == -32602,
              json.dumps(rm, ensure_ascii=False)[:300])
        ra = adapter.rpc({"task": {"op": "CALC", "expr": "1+1",
                                   "caller": "owner"}})
        check("不对称 适配层转发宿主身份(不认证)",
              ra.get("ok") is True and ra.get("caller_role") == "owner",
              json.dumps(ra, ensure_ascii=False)[:300])

        # program:原生/适配层有且等价,MCP 无此工具
        prog = {"steps": [{"op": "CALC", "expr": "2+3"},
                          {"op": "CALC", "expr": "$0.value*2"}]}
        rn = native.rpc({"v": 1, "id": 91, "type": "program",
                         "payload": prog})
        ra = adapter.rpc({"program": dict(prog, caller="operator")})
        check("不对称 program原生=适配层",
              norm(rn.get("result")) == norm(ra),
              f"native={json.dumps(norm(rn.get('result')), ensure_ascii=False)[:200]} "
              f"adapter={json.dumps(norm(ra), ensure_ascii=False)[:200]}")
        rm = mcp.rpc({"jsonrpc": "2.0", "id": 91, "method": "tools/call",
                      "params": {"name": "coreshell_program",
                                 "arguments": prog}})
        check("不对称 MCP无program工具",
              rm.get("error", {}).get("code") == -32602,
              json.dumps(rm, ensure_ascii=False)[:300])

        # 未知 op:原生/适配层 ok=false,MCP 协议层 -32602,都拒
        rn = native.rpc({"v": 1, "id": 92, "type": "call",
                         "payload": {"op": "NOPE_XYZ"}})
        ra = adapter.rpc({"task": {"op": "NOPE_XYZ", "caller": "operator"}})
        rm = mcp.rpc({"jsonrpc": "2.0", "id": 92, "method": "tools/call",
                      "params": {"name": "coreshell_nope_xyz",
                                 "arguments": {}}})
        check("不对称 未知op三面都拒(层级不同)",
              rn.get("ok") is False and ra.get("ok") is False
              and rm.get("error", {}).get("code") == -32602,
              f"native_ok={rn.get('ok')} adapter_ok={ra.get('ok')} "
              f"mcp={json.dumps(rm, ensure_ascii=False)[:200]}")
    finally:
        for p in (native, mcp, adapter):
            p.close()

    total = 1 + len(CASES) + 6
    print(f"{total - len(fails)}/{total}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
