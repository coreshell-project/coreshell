#!/usr/bin/env python3
"""code mode 编排自检:链式引用、内嵌数字引用、profile 传播、
步内提权拒绝、fail-fast/continue、向前引用拒绝、步数上限。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ab_hub
from code_mode import run_program

fails = []


def chk(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f" {extra}" if extra else ""))
    if not cond:
        fails.append(name)


# 1 链式:CALC 2+3*4=14 -> BASE 14 转十六进制 e
r = run_program({"steps": [
    {"op": "CALC", "expr": "2+3*4"},
    {"op": "BASE", "value": {"$ref": "0.value"}, "to_base": 16},
]}, ab_hub.call)
chk("链式整值引用", r["ok"] and r["steps"][1]["result"]["result"] == "e", str(r)[:200])

# 2 内嵌数字引用拼表达式:(14+1)*2=30
r = run_program({"steps": [
    {"op": "CALC", "expr": "2+3*4"},
    {"op": "CALC", "expr": "($0.value+1)*2"},
]}, ab_hub.call)
chk("内嵌数字引用", r["ok"] and r["steps"][1]["result"]["value"] == 30)

# 3 profile 程序层传播:calc 档拒 QUOTE 步
r = run_program({"profile": "calc", "steps": [
    {"op": "CALC", "expr": "1+1"},
    {"op": "QUOTE", "source": "abc", "anchor": "b"},
]}, ab_hub.call)
chk("profile传播拒绝", not r["ok"] and r["failed_at"] == 1
    and "profile=calc" in r["steps"][1]["result"]["error"])

# 4 步内写 caller 提权拒绝(整程序不跑)
r = run_program({"caller": "viewer", "steps": [
    {"op": "CALC", "expr": "1+1", "caller": "owner"},
]}, ab_hub.call)
chk("步内提权拒绝", not r["ok"] and "防提权" in r["error"])

# 5 fail-fast:第0步失败,第1步 skipped
r = run_program({"steps": [
    {"op": "CALC", "expr": "1/0"},
    {"op": "CALC", "expr": "1+1"},
]}, ab_hub.call)
chk("fail-fast跳过", not r["ok"] and r["steps"][1].get("skipped") is True)

# 6 continue_on_error:失败后独立步照跑
r = run_program({"continue_on_error": True, "steps": [
    {"op": "CALC", "expr": "1/0"},
    {"op": "CALC", "expr": "1+1"},
]}, ab_hub.call)
chk("continue照跑", not r["ok"] and r["completed"] == 1
    and r["steps"][1]["result"]["value"] == 2)

# 7 向前引用拒绝
r = run_program({"steps": [
    {"op": "CALC", "expr": "$1.value+1"},
    {"op": "CALC", "expr": "1+1"},
]}, ab_hub.call)
chk("向前引用拒绝", not r["ok"] and "还没跑" in r["steps"][0]["result"]["error"])

# 8 内嵌字符串引用拒绝(防注入拼表达式)
r = run_program({"steps": [
    {"op": "BASE", "value": 255, "to_base": 16},
    {"op": "CALC", "expr": "$0.result+1"},
]}, ab_hub.call)
chk("内嵌字符串拒绝", not r["ok"] and "只许数字" in r["steps"][1]["result"]["error"])

# 9 步数上限
r = run_program({"steps": [{"op": "CALC", "expr": "1"}] * 33}, ab_hub.call)
chk("步数上限", not r["ok"] and "1..32" in r["error"])

print(f"\n{9 - len(fails)}/9 过" + (f",失败 {fails}" if fails else ""))
sys.exit(1 if fails else 0)
