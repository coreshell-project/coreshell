#!/usr/bin/env python3
"""宿主适配层(协议第9节):外部 harness 只作可选宿主,适配层把核库挂进去。

本文件是最小 stdio 适配:JSON Lines 进出,每行一个请求
  {"task": {...}}    -> ab_hub.call(task)
  {"program": {...}} -> ab_hub.run_program(program)   (code mode 编排)
每行回一个 JSON 结果。适配层不做路由、不做验算、不决定采不采信核输出:
profile/权限/验算门全在壳内(ab_hub),宿主模型没有绕过的入口。
caller 角色由宿主认证后写进 task 传入,适配层原样转发不增删——
它不认证、也不替宿主背书身份(同 permissions.py 口径)。
畸形行回 {"ok": false, "error_kind": "adapter_bad_request"} 不崩进程,
宿主一行写错不该带走整个核库连接。
接入成功的标准是契约测试双跑(check_adapter_contract.py):
同一套用例在原生壳(进程内 ab_hub.call)与本适配层(子进程 stdio)
各跑一遍,结果逐项一致(trust_belief 计数随事件流增长,归一化时剔除)。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ab_hub


def handle(req):
    if not isinstance(req, dict):
        return {"ok": False, "error_kind": "adapter_bad_request",
                "error": "请求须是 JSON 对象 {task:...} 或 {program:...}"}
    if "task" in req:
        if not isinstance(req["task"], dict):
            return {"ok": False, "error_kind": "adapter_bad_request",
                    "error": "task 须是对象"}
        return ab_hub.call(req["task"])
    if "program" in req:
        if not isinstance(req["program"], dict):
            return {"ok": False, "error_kind": "adapter_bad_request",
                    "error": "program 须是对象"}
        return ab_hub.run_program(req["program"])
    return {"ok": False, "error_kind": "adapter_bad_request",
            "error": "请求缺 task/program 键"}


def main():
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError as e:
            resp = {"ok": False, "error_kind": "adapter_bad_request",
                    "error": f"JSON 解析失败: {e}"}
        else:
            try:
                resp = handle(req)
            except Exception as e:  # 壳内异常也不许带走连接,如实回错
                resp = {"ok": False, "error_kind": "adapter_internal",
                        "error": f"{type(e).__name__}: {e}"}
        out.write(json.dumps(resp, ensure_ascii=False) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
