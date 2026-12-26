#!/usr/bin/env python3
"""适配层契约测试双跑(协议第9节接入标准):同一套用例在原生壳
(进程内 ab_hub.call/run_program)与宿主适配层(adapter_stdio.py 子进程
JSON Lines)各跑一遍,结果逐项一致才算接入成功。

归一化只剔 trust_belief:它是事件流后验计数,原生跑完适配再跑计数必然
增长,比的是路由/验算/拒绝口径,不是计数本身。其余字段逐字比。
用例覆盖:代码核、基因组核、查表、ASK 答与拒、未知 op、profile 放行
与拒绝、权限 viewer 拒读文件/owner 放行、code mode 程序与 profile
传播。畸形行只测适配层自身健壮性(原生壳无对应入口),单独计。
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import ab_hub

CASES = [
    ("代码核CALC", {"task": {"op": "CALC", "expr": "3+4*2"}}),
    ("基因组COPY", {"task": {"op": "COPY", "values": [0.2, 0.9, 0.4]}}),
    ("代码路COPY_CODE", {"task": {"op": "COPY_CODE",
                                  "values": [0.2, 0.9, 0.4]}}),
    ("查表EN_PAST_WORD", {"task": {"op": "EN_PAST_WORD", "word": "go"}}),
    ("ASK答过去式", {"task": {"op": "ASK", "q": "go的过去式"}}),
    ("ASK答排序", {"task": {"op": "ASK", "q": "把 3 1 4 1 5 9 排序"}}),
    ("ASK拒开放问题", {"task": {"op": "ASK", "q": "写一首诗"}}),
    ("未知op拒绝", {"task": {"op": "NOPE_XYZ"}}),
    ("profile exact放查表", {"task": {"op": "CALC", "expr": "2+3*4",
                                       "profile": "exact"}}),
    ("profile calc拒COPY", {"task": {"op": "COPY",
                                      "values": [0.2, 0.9, 0.4],
                                      "profile": "calc"}}),
    ("profile text放QUOTE", {"task": {"op": "QUOTE",
                                       "source": "abc核壳xyz",
                                       "anchor": "核壳",
                                       "profile": "text"}}),
    ("未知profile拒绝", {"task": {"op": "COPY", "values": [0.2, 0.9, 0.4],
                                  "profile": "nope"}}),
    ("viewer拒读文件", {"task": {"op": "QUOTE",
                                  "source_file": "ROADMAP.md",
                                  "anchor": "核壳", "caller": "viewer"}}),
    ("owner读文件放行", {"task": {"op": "QUOTE",
                                   "source_file": "ROADMAP.md",
                                   "anchor": "核壳", "caller": "owner"}}),
    ("未知caller拒绝", {"task": {"op": "CALC", "expr": "1+1",
                                  "caller": "intruder"}}),
    ("code mode链式", {"program": {"steps": [
        {"op": "CALC", "expr": "2+3*4"},
        {"op": "BASE", "value": {"$ref": "0.value"}, "to_base": 16}]}}),
    ("code mode profile传播", {"program": {"profile": "calc", "steps": [
        {"op": "CALC", "expr": "1+1"},
        {"op": "QUOTE", "source": "abc", "anchor": "b"}]}}),
    ("code mode步内提权拒绝", {"program": {"caller": "viewer", "steps": [
        {"op": "CALC", "expr": "1+1", "caller": "owner"}]}}),
]


def norm(x):
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items() if k != "trust_belief"}
    if isinstance(x, list):
        return [norm(v) for v in x]
    return x


def native(req):
    if "task" in req:
        return ab_hub.call(req["task"])
    return ab_hub.run_program(req["program"])


def main():
    fails = []
    # 原生壳先跑
    expected = [norm(native(req)) for _, req in CASES]
    # 适配层子进程跑同一套 + 两行畸形输入
    lines = [json.dumps(req, ensure_ascii=False) for _, req in CASES]
    lines += ["这不是JSON", json.dumps({"neither": 1})]
    proc = subprocess.run(
        [sys.executable, os.path.join(HERE, "adapter_stdio.py")],
        input="\n".join(lines) + "\n", capture_output=True, text=True,
        cwd=os.path.dirname(HERE), timeout=120)
    if proc.returncode != 0:
        print(f"FAIL 适配层子进程退出码 {proc.returncode}\n{proc.stderr[-800:]}")
        return 1
    got_lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    if len(got_lines) != len(lines):
        print(f"FAIL 适配层回行数 {len(got_lines)} != 请求 {len(lines)}")
        return 1
    for (name, _), exp, ln in zip(CASES, expected, got_lines):
        got = norm(json.loads(ln))
        ok = got == exp
        print(("PASS " if ok else "FAIL ") + name)
        if not ok:
            fails.append(name)
            print("  native :", json.dumps(exp, ensure_ascii=False)[:300])
            print("  adapter:", json.dumps(got, ensure_ascii=False)[:300])
    for name, ln in zip(["畸形JSON不崩", "缺task/program键不崩"],
                        got_lines[len(CASES):]):
        r = json.loads(ln)
        ok = r.get("ok") is False and \
            r.get("error_kind") == "adapter_bad_request"
        print(("PASS " if ok else "FAIL ") + name)
        if not ok:
            fails.append(name)
    total = len(CASES) + 2
    print(f"{total - len(fails)}/{total}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
