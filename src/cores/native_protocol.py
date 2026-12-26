#!/usr/bin/env python3
"""核壳原生协议 v1(协议第15节):独立于 MCP 的自有线协议。

MCP 是传输皮兼容层;原生协议是语义本体:保证字段、拒绝码、身份边界
都在协议里,不靠客户端自觉。绑定:stdio JSON Lines(本文件),
语义与传输分离,HTTP/WebSocket 绑定复用同一信封。

请求信封:{"v":1,"id":<任意>,"type":"hello|call|program|task_graph|describe|core_*",
           "payload":{...}}
响应信封:{"v":1,"id":<同请求>,"ok":bool,
           "result":... | "error":{"kind":...,"message":...},
           "meta":{"source","provenance","verified","domain_zone","route"}}
身份只由启动参数 --caller/--profile 定;payload 里带 caller/grants/profile
与启动身份不一致直接拒(protocol_privilege),一致也以启动身份为准。
核生命周期消息 core_propose/core_verify/core_register/core_deprecate/
core_rollback/core_list_versions(2026-12-26):提议权 operator/owner、
登记权在 verify 验算门、停用/回滚权在 owner;register 的 owner 批准
以启动身份 caller=owner 为准,payload 自报 approve/grants 不算数
(grants 自报已拒;approve 字段忽略不采信)。MCP 面不暴露生命周期。
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ab_hub

PROTOCOL = "coreshell/1"
TYPES = ("hello", "call", "program", "task_graph", "describe",
         "core_propose", "core_verify", "core_register",
         "core_deprecate", "core_rollback", "core_list_versions")


def _meta(result):
    if not isinstance(result, dict):
        return {}
    keys = ("source", "provenance", "verified", "domain_zone", "route",
            "credit", "core_id")
    return {k: result[k] for k in keys if k in result}


def handle(req, caller="external", profile=None):
    rid = req.get("id") if isinstance(req, dict) else None

    def err(kind, message):
        return {"v": 1, "id": rid, "ok": False,
                "error": {"kind": kind, "message": message}, "meta": {}}

    if not isinstance(req, dict):
        return err("protocol_bad_request", "请求须是 JSON 对象")
    if req.get("v") != 1:
        return err("protocol_version",
                   f"只支持 v=1,收到 {req.get('v')!r};先发 hello 协商")
    rtype = req.get("type")
    if rtype not in TYPES:
        return err("protocol_bad_request",
                   f"未知 type {rtype!r},只认 {'/'.join(TYPES)}")
    payload = req.get("payload") or {}
    if not isinstance(payload, dict):
        return err("protocol_bad_request", "payload 须是对象")
    for field, launch in (("caller", caller), ("profile", profile)):
        if field in payload and payload[field] != launch:
            return err("protocol_privilege",
                       f"payload.{field} 与启动身份不一致,身份不由消息自报")
    if "grants" in payload:
        return err("protocol_privilege",
                   "grants 不由消息自报,由启动参数与壳内权限层定")
    try:
        if rtype == "hello":
            from cores import schema_export
            tools = schema_export.build(profile=profile)
            result = {"protocol": PROTOCOL, "types": list(TYPES),
                      "caller": caller, "profile": profile,
                      "tools": len(tools),
                      "guarantee_fields": ["source", "provenance",
                                           "verified", "domain_zone",
                                           "route"],
                      "refusal_is_error": True}
        elif rtype == "describe":
            from cores import schema_export
            result = {"tools": schema_export.build(profile=profile)}
        elif rtype == "call":
            task = {k: v for k, v in payload.items()
                    if k not in ("caller", "profile")}
            task["caller"] = caller
            if profile:
                task["profile"] = profile
            result = ab_hub.call(task)
        elif rtype == "program":
            prog = {k: v for k, v in payload.items()
                    if k not in ("caller", "profile")}
            prog["caller"] = caller
            if profile:
                prog["profile"] = profile
            result = ab_hub.run_program(prog)
        elif rtype.startswith("core_"):
            from cores import lifecycle as lc
            if rtype == "core_propose":
                result = lc.propose(payload.get("manifest") or {},
                                    caller=caller)
            elif rtype == "core_verify":
                result = lc.verify(payload.get("proposal_id", ""),
                                   caller=caller)
            elif rtype == "core_register":
                # owner 批准 = 启动身份本身;payload approve 不采信
                result = lc.register(payload.get("proposal_id", ""),
                                     caller=caller,
                                     approve=(caller == "owner"),
                                     grants=(["irreversible_write",
                                              "physical"]
                                             if caller == "owner"
                                             else None))
            elif rtype == "core_deprecate":
                result = lc.deprecate(payload.get("op", ""), caller=caller)
            elif rtype == "core_rollback":
                result = lc.rollback(payload.get("op", ""),
                                     payload.get("version"), caller=caller)
            else:
                result = lc.list_versions(payload.get("op"))
        else:  # task_graph
            from cores.task_graph import run_task
            result = run_task(payload)
    except Exception as e:
        return err("protocol_internal", f"{type(e).__name__}: {e}")
    ok = bool(result.get("ok", True)) if isinstance(result, dict) else True
    resp = {"v": 1, "id": rid, "ok": ok, "meta": _meta(result)}
    if ok:
        resp["result"] = result
    else:
        resp["error"] = {
            "kind": result.get("error_kind", "core_refusal"),
            "message": result.get("error", "核拒绝")}
        resp["result"] = result
    return resp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--caller", default="external")
    ap.add_argument("--profile", default=None)
    args = ap.parse_args()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError as e:
            resp = {"v": 1, "id": None, "ok": False,
                    "error": {"kind": "protocol_bad_request",
                              "message": f"JSON 解析失败: {e}"},
                    "meta": {}}
        else:
            resp = handle(req, caller=args.caller, profile=args.profile)
        sys.stdout.write(json.dumps(resp, ensure_ascii=False,
                                    default=str) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
