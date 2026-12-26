#!/usr/bin/env python3
"""核壳 code mode 编排(借件④,2026-12-26 落地)。

一段程序编排多核调用:调用方给 steps 列表,每步是一个普通中枢
task,后步用 $ref 引前步结果字段。壳只做编排,不代答——每步仍走
ab_hub.call 的 profile 过滤、权限定级、验算门与事件流,功劳与
拒绝都按单步原样保留。

规矩写死:
  - 步数 1..32,每步须是带 op 的 dict;
  - $ref 只许引更早的步:{"$ref": "0.value"} 整值引用,或字符串
    内嵌 "$0.value+1"(内嵌只许数字/布尔,防字符串注入拼表达式);
  - profile/caller/grants 只许写在程序层并向下传播,步内出现即
    拒绝——编排不能成为提权通道;
  - 默认 fail-fast:一步失败,余步标 skipped 不执行;
    continue_on_error=True 才继续(引失败步的步会因 ref 缺失失败);
  - 不 eval 任何调用方代码,程序只是数据。
  - 任务级版本钉住:开始时快照所涉核版本(snapshot_fn 注入),
    整段程序钉住快照版,中途 register 新版不影响在跑程序;
    deprecate/rollback 安全动作例外立即生效(见 lifecycle)。
    快照只由壳生成,program/步内自带版本字段拒绝防伪造旧版。
"""
import copy
import re

MAX_STEPS = 32
_REF_RE = re.compile(r"\$(\d+)\.([A-Za-z_][A-Za-z0-9_.]*)")
_WHOLE_REF_RE = re.compile(r"^\$(\d+)\.([A-Za-z_][A-Za-z0-9_.]*)$")
_GUARD_KEYS = ("profile", "caller", "grants", "_version_pin",
               "version_pin", "version_snapshot")


class _RefError(Exception):
    pass


def _lookup(results, idx, path):
    if idx >= len(results):
        raise _RefError(f"$ref 引第{idx}步,但它还没跑(只许引更早的步)")
    cur = results[idx]
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise _RefError(f"$ref ${idx}.{path} 字段不存在")
        cur = cur[part]
    return cur


def _resolve(value, results):
    if isinstance(value, dict):
        if set(value) == {"$ref"}:
            m = re.match(r"^\$?(\d+)\.([A-Za-z_][A-Za-z0-9_.]*)$",
                         str(value["$ref"]))
            if not m:
                raise _RefError(f"$ref 格式须 '步号.字段',收到 {value['$ref']!r}")
            return copy.deepcopy(_lookup(results, int(m.group(1)), m.group(2)))
        return {k: _resolve(v, results) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve(v, results) for v in value]
    if isinstance(value, str):
        m = _WHOLE_REF_RE.match(value)
        if m:
            return copy.deepcopy(_lookup(results, int(m.group(1)), m.group(2)))

        def sub(mm):
            v = _lookup(results, int(mm.group(1)), mm.group(2))
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise _RefError(
                    f"字符串内嵌 $ref 只许数字,${mm.group(1)}.{mm.group(2)}"
                    f" 是 {type(v).__name__};整值引用用 {{\"$ref\": ...}}")
            return repr(v)
        return _REF_RE.sub(sub, value)
    return value


def run_program(program, call_fn, snapshot_fn=None):
    """program: {steps:[task...], profile?, caller?, grants?,
    continue_on_error?};call_fn: (task, pin)->result(即 ab_hub.call),
    无 snapshot_fn 时 call_fn 只收 task(旧调用口径,不钉版)。
    snapshot_fn: ops->version_snapshot,壳注入。"""
    if not isinstance(program, dict):
        return dict(ok=False, error="program 须是 dict")
    steps = program.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        return dict(ok=False,
                    error=f"steps 须是 1..{MAX_STEPS} 步的列表")
    for i, s in enumerate(steps):
        if not isinstance(s, dict) or not isinstance(s.get("op"), str):
            return dict(ok=False, error=f"第{i}步须是带 op 的 dict")
        bad = [k for k in _GUARD_KEYS if k in s]
        if bad:
            return dict(ok=False,
                        error=f"第{i}步含 {'/'.join(bad)}:profile/caller/"
                              "grants 只许写程序层,版本快照只由壳生成,"
                              "步内拒绝防提权/伪造旧版")
    forged = [k for k in ("_version_pin", "version_pin",
                          "version_snapshot") if k in program]
    if forged:
        return dict(ok=False,
                    error=f"program 含 {'/'.join(forged)}:版本快照只由"
                          "壳在开始时生成,不接受调用方自带")
    guard = {k: program[k] for k in ("profile", "caller", "grants")
             if k in program}
    snapshot = snapshot_fn([s["op"] for s in steps]) \
        if snapshot_fn else None
    cont = bool(program.get("continue_on_error"))
    results, out, failed_at = [], [], None
    for i, s in enumerate(steps):
        if failed_at is not None and not cont:
            out.append(dict(step=i, op=s["op"], ok=False, skipped=True,
                            error=f"第{failed_at}步失败,fail-fast 跳过"))
            results.append(dict(ok=False, skipped=True))
            continue
        try:
            task = _resolve(copy.deepcopy(s), results)
        except _RefError as e:
            r = dict(ok=False, op=s["op"], error=str(e))
            results.append(r)
            out.append(dict(step=i, op=s["op"], ok=False, result=r))
            if failed_at is None:
                failed_at = i
            continue
        task.update(guard)
        if snapshot is not None:
            r = call_fn(task, snapshot.get(s["op"]))
        else:
            r = call_fn(task)
        results.append(r)
        out.append(dict(step=i, op=s["op"], ok=bool(r.get("ok")),
                        core_version=r.get("core_version"),
                        pinned=r.get("pinned"),
                        pinned_version=r.get("pinned_version"),
                        safety_override=r.get("safety_override"),
                        result=r))
        if not r.get("ok") and failed_at is None:
            failed_at = i
    return dict(ok=failed_at is None, steps=out,
                completed=sum(1 for o in out if o["ok"]),
                failed_at=failed_at, version_snapshot=snapshot,
                note="code mode 只编排,每步走中枢 profile/权限/验算/事件流")
