#!/usr/bin/env python3
"""机器可读事件流(append-only):核壳借件③,2026-12-26 落地。

每行一个 JSON 事件,schema v1:
  v, seq(单调递增), ts(ISO UTC), type, op, core_id, route, source,
  ok, verified, trust, error_kind, latency_ms
route 在发出时由中枢路由决定标注(code/genome/lookup/router/rejected),
不事后从结果猜——旧 ab_hub_log.jsonl 799/898 条无 source 字段,
coreness 分档算不准,就是缺这一步。
事件流只追加不改写;写失败不许拖垮核调用本身(调用方 try 包裹)。
"""
import json, os, time

HERE = os.path.dirname(os.path.abspath(__file__))
EVENTS = os.path.join(HERE, "events.jsonl")


def _next_seq():
    try:
        with open(EVENTS, "rb") as f:
            f.seek(0, os.SEEK_END)
            pos = f.tell()
            if pos == 0:
                return 1
            # 从尾部回读最后一行取 seq,文件大了也不全扫
            back = min(pos, 65536)
            f.seek(pos - back)
            last = f.read().decode("utf-8", "ignore").strip().splitlines()[-1]
            return int(json.loads(last).get("seq", 0)) + 1
    except (OSError, ValueError, IndexError):
        return 1


def emit(type_, op=None, core_id=None, route=None, source=None, ok=None,
         verified=None, trust=None, error_kind=None, latency_ms=None,
         **extra):
    ev = dict(v=1, seq=_next_seq(),
              ts=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              type=type_, op=op, core_id=core_id, route=route,
              source=source, ok=ok, verified=verified, trust=trust,
              error_kind=error_kind,
              latency_ms=round(latency_ms, 3) if latency_ms is not None else None)
    ev.update(extra)
    with open(EVENTS, "a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


def read_events(path=EVENTS):
    out = []
    if not os.path.exists(path):
        return out
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out
