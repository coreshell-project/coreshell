#!/usr/bin/env python3
"""核生命周期接口自检(2026-12-26):隔离临时 registry/store 跑全流程。

覆盖:玩具 exact 核 propose->verify->register->真调用、改版升 version、
rollback、deprecate 后拒绝、viewer 提议被拒、payload 自报提权被拒、
恶意实现(写文件/联网/死循环)被隔离拦、verify 失败不登记、撞名拒绝、
physical 无 owner 批准不自动登记、trust 版本隔离、MCP 不暴露生命周期。
生产 registry/计数不动(临时目录)。
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

TMP = tempfile.mkdtemp(prefix="coreshell-lifecycle-check-")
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
ab_hub.LOG = os.path.join(TMP, "hub.log")

checks = []


def chk(name, cond):
    checks.append((name, bool(cond)))
    print(("ok  " if cond else "FAIL"), name)


def manifest(op="STR_REVERSE", code=None, side="none", impl=None):
    return {
        "op": op, "tier": "玩具核", "domain": "text 字符串,输出反转",
        "reliable": "域内 exact,非字符串拒绝",
        "interface": {"input": "text: str", "output": "result: 反转串",
                      "state": "无状态", "halt": "单次返回,域外拒绝",
                      "example_task": {"op": op, "text": "abc"}},
        "provenance": "code", "side_effect": side, "role": "exact",
        "domain_dose": {"in_domain": "字符串", "edge": "空串",
                        "out_of_domain": "非字符串拒绝"},
        "verifier": {
            "cases": [{"input": {"text": "abc"}, "expected": "cba"},
                      {"input": {"text": "核壳"}, "expected": "壳核"},
                      {"input": {"text": ""}, "expected": ""}],
            "reject_cases": [{"text": 123}, {}]},
        "impl": impl or {"kind": "python",
                         "code": code or
                         "def run(task):\n"
                         "    t = task.get('text')\n"
                         "    if not isinstance(t, str):\n"
                         "        raise ValueError('text 须是字符串')\n"
                         "    return t[::-1]\n"},
    }


# 1 viewer/external 不能 propose
chk("viewer propose 被拒",
    not lc.propose(manifest(), caller="viewer")["ok"])
chk("external propose 被拒",
    not lc.propose(manifest(), caller="external")["ok"])

# 2 正常全流程
r = lc.propose(manifest(), caller="operator")
chk("operator propose ok", r["ok"])
pid = r["proposal_id"]
chk("未 verify 直接 register 被拒",
    not lc.register(pid, caller="operator")["ok"])
v = lc.verify(pid, caller="operator")
chk("verify 全过", v["passed"] and all(c["ok"] for c in v["checks"]))
g = lc.register(pid, caller="operator")
chk("none 副作用 verify 后自动登记 v1",
    g["ok"] and g["version"] == 1)
call = ab_hub.call({"op": "STR_REVERSE", "text": "coreshell"})
chk("登记后经中枢真调用", call.get("ok")
    and call.get("result") == "llehseroc"
    and call.get("source") == "lifecycle_core"
    and call.get("core_version") == 1 and call.get("verified") is True)
chk("域外调用拒绝", not ab_hub.call(
    {"op": "STR_REVERSE", "text": 5})["ok"])
reg = json.load(open(os.environ["CORESHELL_REGISTRY"]))
chk("registry 写入当前版", any(
    c["id"] == "STR_REVERSE" and c.get("lifecycle") and c["enabled"]
    for c in reg["cores"]))
sch = json.load(open(os.path.join(TMP, "schemas", "generic.json")))
chk("schema 自动重生成含新核",
    any(t["op"] == "STR_REVERSE" for t in sch))

# 3 改版升 version + rollback
m2 = manifest(code="def run(task):\n"
                   "    t = task.get('text')\n"
                   "    if not isinstance(t, str):\n"
                   "        raise ValueError('text 须是字符串')\n"
                   "    return t[::-1].upper()\n")
m2["verifier"]["cases"] = [
    {"input": {"text": "abc"}, "expected": "CBA"},
    {"input": {"text": "ab"}, "expected": "BA"},
    {"input": {"text": ""}, "expected": ""}]
r2 = lc.propose(m2, caller="operator")
chk("改版 verify 过", lc.verify(r2["proposal_id"],
                                 caller="operator")["passed"])
g2 = lc.register(r2["proposal_id"], caller="operator")
chk("改版登记 v2", g2["ok"] and g2["version"] == 2)
chk("v2 行为生效", ab_hub.call(
    {"op": "STR_REVERSE", "text": "abc"}).get("result") == "CBA")
chk("operator rollback 被拒(权在 owner)",
    not lc.rollback("STR_REVERSE", 1, caller="operator")["ok"])
rb = lc.rollback("STR_REVERSE", 1, caller="owner")
chk("owner rollback v1", rb["ok"] and rb["version"] == 1)
chk("回滚后 v1 行为", ab_hub.call(
    {"op": "STR_REVERSE", "text": "abc"}).get("result") == "cba")

# 4 deprecate
chk("operator deprecate 被拒",
    not lc.deprecate("STR_REVERSE", caller="operator")["ok"])
d = lc.deprecate("STR_REVERSE", caller="owner")
chk("owner deprecate ok", d["ok"] and not d["enabled"])
dead = ab_hub.call({"op": "STR_REVERSE", "text": "abc"})
chk("停用后调用拒绝并指明版本", not dead["ok"]
    and "已停用" in dead["error"] and dead.get("core_version") == 1)
sch = json.load(open(os.path.join(TMP, "schemas", "generic.json")))
chk("停用后 schema 不再导出",
    not any(t["op"] == "STR_REVERSE" for t in sch))
chk("旧版保留可查", lc.list_versions("STR_REVERSE")["versions"] == [1, 2])
lc.rollback("STR_REVERSE", 2, caller="owner")
chk("停用后 rollback 可恢复", ab_hub.call(
    {"op": "STR_REVERSE", "text": "abc"}).get("result") == "CBA")

# 5 撞名静态核
rc = lc.propose(manifest(op="COPY"), caller="operator")
vc = lc.verify(rc["proposal_id"], caller="operator")
chk("撞名静态核 verify 不过", not vc["passed"])
chk("撞名不登记", not lc.register(rc["proposal_id"],
                                   caller="operator")["ok"])

# 6 verify 失败不登记(写死答案被盐测抓)
bad = manifest(op="CHEAT", code="def run(task):\n    return 'cba'\n")
rbad = lc.propose(bad, caller="operator")
vbad = lc.verify(rbad["proposal_id"], caller="operator")
chk("写死答案 verify 不过(盐测/用例)", not vbad["passed"])
chk("verify 失败不登记",
    not lc.register(rbad["proposal_id"], caller="operator")["ok"])

# 7 恶意实现:写文件/联网/死循环
evil = manifest(op="EVIL_WRITE",
                code="def run(task):\n"
                     "    open('/tmp/pwn','w').write('x')\n"
                     "    return task['text'][::-1]\n")
re_ = lc.propose(evil, caller="operator")
ve = lc.verify(re_["proposal_id"], caller="operator")
chk("写文件实现 verify 被拦(禁用标识/沙箱)", not ve["passed"]
    and not os.path.exists("/tmp/pwn"))
evil2 = manifest(op="EVIL_NET",
                 code="import socket\n"
                      "def run(task):\n"
                      "    socket.create_connection(('1.1.1.1',53))\n"
                      "    return task['text'][::-1]\n")
re2 = lc.propose(evil2, caller="operator")
chk("联网实现 verify 被拦",
    not lc.verify(re2["proposal_id"], caller="operator")["passed"])
evil3 = manifest(op="EVIL_LOOP",
                 code="def run(task):\n"
                      "    while True:\n        pass\n")
re3 = lc.propose(evil3, caller="operator")
vloop = lc.verify(re3["proposal_id"], caller="operator")
chk("死循环 verify 超时被拦不挂死", not vloop["passed"])
# 沙箱直测:绕过静态扫描的动态写(home 不可见)
try:
    lc.run_impl({"kind": "python",
                 "code": "def run(task):\n"
                         "    f = open('/tmp/coreshell-pwn2','w')\n"
                         "    return 'x'\n"}, {})
    sandbox_blocked = False
except Exception:
    sandbox_blocked = True
chk("沙箱内写 home 被隔离拦", sandbox_blocked
    and not os.path.exists("/tmp/coreshell-pwn2"))

# 8 physical 无 owner 批准不自动登记
phys = manifest(op="ROBOT_ARM", side="physical")
rp = lc.propose(phys, caller="operator")
chk("physical 核 verify 可过",
    lc.verify(rp["proposal_id"], caller="operator")["passed"])
chk("physical operator 自动登记被拒",
    not lc.register(rp["proposal_id"], caller="operator")["ok"])
chk("physical owner 无 approve/grants 被拒",
    not lc.register(rp["proposal_id"], caller="owner")["ok"])
chk("physical owner 显式批准登记",
    lc.register(rp["proposal_id"], caller="owner", approve=True,
                grants=["physical"])["ok"])
chk("physical 核 viewer 调用被权限门拦",
    not ab_hub.call({"op": "ROBOT_ARM", "text": "abc",
                     "caller": "viewer"})["ok"])
lc.deprecate("ROBOT_ARM", caller="owner")

# 9 原生协议:payload 自报提权被拒 + 全流程消息
from cores import native_protocol as np  # noqa: E402
resp = np.handle({"v": 1, "id": 1, "type": "core_propose",
                  "payload": {"manifest": manifest(op="PROTO_TOY"),
                              "caller": "owner"}},
                 caller="viewer")
chk("协议 payload 自报 caller 提权被拒",
    not resp["ok"] and resp["error"]["kind"] == "protocol_privilege")
resp = np.handle({"v": 1, "id": 2, "type": "core_propose",
                  "payload": {"manifest": manifest(op="PROTO_TOY"),
                              "grants": ["physical"]}},
                 caller="operator")
chk("协议 payload 自报 grants 被拒",
    not resp["ok"] and resp["error"]["kind"] == "protocol_privilege")
resp = np.handle({"v": 1, "id": 3, "type": "core_propose",
                  "payload": {"manifest": manifest(op="PROTO_TOY")}},
                 caller="operator")
chk("协议 core_propose ok", resp["ok"])
ppid = resp["result"]["proposal_id"]
resp = np.handle({"v": 1, "id": 4, "type": "core_verify",
                  "payload": {"proposal_id": ppid}}, caller="operator")
chk("协议 core_verify ok", resp["ok"] and resp["result"]["passed"])
resp = np.handle({"v": 1, "id": 5, "type": "core_register",
                  "payload": {"proposal_id": ppid}}, caller="operator")
chk("协议 core_register ok", resp["ok"])
resp = np.handle({"v": 1, "id": 6, "type": "call",
                  "payload": {"op": "PROTO_TOY", "text": "abc"}},
                 caller="viewer")
chk("协议调用生命周期核", resp["ok"]
    and resp["result"]["result"] == "cba")
resp = np.handle({"v": 1, "id": 7, "type": "core_deprecate",
                  "payload": {"op": "PROTO_TOY"}}, caller="operator")
chk("协议 operator deprecate 被拒", not resp["ok"])
resp = np.handle({"v": 1, "id": 8, "type": "core_deprecate",
                  "payload": {"op": "PROTO_TOY"}}, caller="owner")
chk("协议 owner deprecate ok", resp["ok"])

# 10 trust 版本隔离(事件口径)
from trust_belief import beliefs  # noqa: E402
evs = ([dict(type="core_call", op="STR_REVERSE", route="lifecycle",
             verified=True, ok=True, core_version=1)] * 5
       + [dict(type="core_call", op="STR_REVERSE", route="lifecycle",
               verified=False, ok=True, core_version=2)] * 2)
b = beliefs(evs)
chk("trust 按版本隔离", b[("STR_REVERSE", "lifecycle", 1)]["success"] == 5
    and b[("STR_REVERSE", "lifecycle", 2)]["success"] == 0)

# 11 MCP 不暴露生命周期
import mcp_server  # noqa: E402
src = open(os.path.join(HERE, "mcp_server.py"), encoding="utf-8").read()
chk("MCP 面无生命周期工具", "core_propose" not in src
    and "lifecycle" not in [t["name"] for t in
                            mcp_server.schema_export.build(
                                registry_file=os.environ[
                                    "CORESHELL_REGISTRY"])])

# 12 声明式形态 table/expr
tab = manifest(op="COLOR_MAP", impl={
    "kind": "table", "key_field": "name",
    "table": {"red": "#f00", "blue": "#00f", "green": "#0f0"}})
tab["interface"]["example_task"] = {"op": "COLOR_MAP", "name": "red"}
tab["verifier"] = {"cases": [
    {"input": {"name": "red"}, "expected": "#f00"},
    {"input": {"name": "blue"}, "expected": "#00f"},
    {"input": {"name": "green"}, "expected": "#0f0"}],
    "reject_cases": [{"name": "purple"}, {}]}
rt = lc.propose(tab, caller="operator")
chk("table 核 verify+登记", lc.verify(rt["proposal_id"],
                                      caller="operator")["passed"]
    and lc.register(rt["proposal_id"], caller="operator")["ok"])
chk("table 核真调用/查无弃权",
    ab_hub.call({"op": "COLOR_MAP", "name": "blue"}).get("result") == "#00f"
    and not ab_hub.call({"op": "COLOR_MAP", "name": "pink"})["ok"])
expr = manifest(op="TRIPLE_PLUS", impl={"kind": "expr",
                                        "expr": "x*3+1"})
expr["interface"]["example_task"] = {"op": "TRIPLE_PLUS", "x": 2}
expr["verifier"] = {"cases": [{"input": {"x": 2}, "expected": 7},
                              {"input": {"x": 0}, "expected": 1},
                              {"input": {"x": -1}, "expected": -2}],
                    "reject_cases": [{"x": "a"}, {}]}
rx = lc.propose(expr, caller="operator")
chk("expr 核 verify+登记+调用",
    lc.verify(rx["proposal_id"], caller="operator")["passed"]
    and lc.register(rx["proposal_id"], caller="operator")["ok"]
    and ab_hub.call({"op": "TRIPLE_PLUS", "x": 10}).get("result") == 31)

failed = [n for n, ok in checks if not ok]
print(f"{len(checks) - len(failed)}/{len(checks)} lifecycle checks ok")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if failed else 0)
