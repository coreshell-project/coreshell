#!/usr/bin/env python3
"""registry -> function calling schema(多模型接入第一件,2026-12-26)。

同一份 registry.json 生成四种工具声明:generic JSON Schema、
OpenAI tools、Anthropic tools、Gemini functionDeclarations。
调度模型换哪家,核库不动;生成物只描述接口,路由与验算仍在壳内。

口径:
- 可调用 op 去重:_CODE 登记与基因组登记合并成一个工具,
  core 参数 enum[code, genome] 默认 code(精确核默认路由);
  只有代码核的 QUOTE 单独成工具,无 core 参数。
- 参数类型由 example_task 实值推断 + 字段覆盖表(枚举/可选)。
- description 带 provenance/domain/reliable/拒绝规矩,模型编码任务
  时看得见域边界;域外调用会被中枢拒绝,不猜。
- --profile 按 cores/profiles.py 过滤工具集(exact/text/calc...),
  与中枢分发前过滤同口径,生成与执行不脱节。

用法:
  python3 cores/schema_export.py            # 写 cores/schemas/*.json
  python3 cores/schema_export.py --format openai --profile exact
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

OPTIONAL = {"days", "date2", "occluded", "predict", "from_base", "to_base",
            "context", "occurrence", "source_file", "start_anchor",
            "end_anchor", "noun_class", "width", "height", "start", "goal",
            "obstacles", "letters", "top_n", "verify_examples",
            "apply_inputs", "name", "max_size", "consts", "examples",
            "language", "code", "convention", "operators", "kind",
            "verb", "adjective", "subject", "tense", "person", "number",
            "gender", "case", "phrase", "numeral", "text", "following_type",
            "syllable", "tone", "direction", "agent", "time", "place",
            "object", "index", "image_base64"}
ENUMS = {
    "form": ["plural", "comparative", "superlative"],
    "genre": ["WIKI", "BOOK", "PAPER"],
    "noun": ["纸", "苹果", "河", "鸡蛋", "桌子", "鱼", "毛巾", "床", "西瓜"],
    "from": ["km", "m", "cm", "mm", "mi", "ft", "in", "kg", "g", "lb", "oz",
             "C", "F", "K"],
    "to": ["km", "m", "cm", "mm", "mi", "ft", "in", "kg", "g", "lb", "oz",
           "C", "F", "K"],
}
# example 实值推不准的字段,手工钉类型
OVERRIDES = {
    "program": {"type": "array", "description": "[[op,k],...] first MOV then ADD/SUB, k integer",
                "items": {"type": "array", "items": {},
                          "prefixItems": [{"type": "string",
                                           "enum": ["MOV", "ADD", "SUB"]},
                                          {"type": "integer"}],
                          "minItems": 2, "maxItems": 2}},
    "pairs": {"type": "array", "description": "[[key,value],...]",
              "items": {"type": "array", "items": {"type": "number"},
                        "minItems": 2, "maxItems": 2}},
    "blocks": {"type": "array", "description": "1-48 blocks x 8 features",
               "items": {"type": "array", "items": {"type": "number"}}},
    "grid": {"type": "array", "description": "rows of # wall . empty S start G goal",
             "items": {"type": "string"}},
    "value": None,  # 按 op 分:CONVERT number,BASE string
}


def infer(v):
    if isinstance(v, bool):
        return {"type": "boolean"}
    if isinstance(v, int):
        return {"type": "integer"}
    if isinstance(v, float):
        return {"type": "number"}
    if isinstance(v, str):
        return {"type": "string"}
    if isinstance(v, list):
        item = infer(v[0]) if v else {}
        return {"type": "array", "items": item}
    return {}


def load_ops(registry_file=None):
    reg = json.load(open(registry_file or os.path.join(HERE, "registry.json"),
                         encoding="utf-8"))
    cores = {c["id"]: c for c in reg["cores"] if c.get("enabled", True)}
    code_ops = {i[:-5] for i in cores if i.endswith("_CODE")}
    ops = {}
    for cid, c in cores.items():
        if cid.endswith("_CODE"):
            base = cid[:-5]
            if base in cores:
                continue  # 与基因组登记合并,描述取代码核口径在下
            ops[base] = (c, False)  # QUOTE:只有代码核
        else:
            ops[cid] = (c, cid in code_ops)
    return ops, code_ops


def tool_for(op, core, has_code):
    iface = core["interface"]
    ex = dict(iface.get("example_task", {}))
    props, required = {}, []
    for field, val in ex.items():
        if field in ("op", "core"):
            continue
        if field in OVERRIDES and OVERRIDES[field] is not None:
            schema = json.loads(json.dumps(OVERRIDES[field]))
        elif field == "value" and op == "BASE":
            schema = {"type": "string"}
        else:
            schema = infer(val)
        if field in ENUMS:
            schema = {"type": "string", "enum": ENUMS[field]}
        props[field] = schema
        if field not in OPTIONAL:
            required.append(field)
    # interface 文本里声明的可选字段补进 schema(example 未必带)
    extra = {"DATE": ["date2"], "QUOTE": ["context", "occurrence",
                                           "start_anchor", "end_anchor"],
             "ZH_MEASURE": ["noun_class"],
             "ROUTE_GRID": ["width", "height", "start", "goal",
                            "obstacles"],
             "ANAGRAM": ["letters", "top_n"],
             "CODE_SYNTH": ["name", "max_size", "consts"],
             "OCR": ["image_path", "min_confidence", "action"]}.get(op, [])
    for field in extra:
        if field not in props:
            props[field] = {"type": "number"} if field == "min_confidence" else {"type": "integer"} if field in (
                "context", "occurrence", "noun_class", "width",
                "height", "top_n", "max_size") else {"type": "string"} if field.endswith(
                "anchor") or field in ("letters", "name", "image_path",
                                       "action") else \
                {"type": "array", "items": {"type": "integer"}} if field == "consts" else {}
    if has_code:
        props["core"] = {"type": "string", "enum": ["code", "genome"],
                         "description": "code=exact core (default route); "
                                        "genome=evolved counterpart, "
                                        "research only, approximate"}
    desc = (f"CoreShell core {op} [{core.get('provenance')}] "
            f"domain: {core.get('domain')}; "
            f"input: {iface.get('input')}; output: {iface.get('output')}; "
            f"reliability: {core.get('reliable')}. "
            f"Out-of-domain input is refused (ok=false), never guessed; "
            f"credit/source is labeled in the result.")
    return {"name": "coreshell_" + op.lower(), "op": op,
            "description": desc,
            "parameters": {"type": "object", "properties": props,
                           "required": required,
                           "additionalProperties": False}}


def build(profile=None, registry_file=None):
    ops, code_ops = load_ops(registry_file)
    if profile:
        from profiles import check
        _reg = json.load(open(registry_file or os.path.join(
            HERE, "registry.json"), encoding="utf-8"))["cores"]
        compiled = tuple(c["id"] for c in _reg
                         if c.get("provenance") == "compiled")
        lifecycle_exact = tuple(c["id"] for c in _reg
                                if c.get("lifecycle")
                                and c.get("role") == "exact"
                                and c.get("enabled", True))
        ops = {op: v for op, v in ops.items()
               if check(profile, op, None, tuple(code_ops), (),
                        compiled, lifecycle_exact)[0]}
    return [tool_for(op, c, has) for op, (c, has) in sorted(ops.items())]


def to_openai(tools):
    return [{"type": "function",
             "function": {"name": t["name"],
                          "description": t["description"],
                          "parameters": t["parameters"],
                          "strict": True}} for t in tools]


def to_anthropic(tools):
    return [{"name": t["name"], "description": t["description"],
             "input_schema": t["parameters"]} for t in tools]


def _gemini_schema(s):
    out = {}
    for k, v in s.items():
        if k == "additionalProperties" or k == "prefixItems":
            continue
        if k == "type":
            out[k] = v.upper()
        elif k == "properties":
            out[k] = {p: _gemini_schema(x) for p, x in v.items()}
        elif k == "items":
            out[k] = _gemini_schema(v) if v else {"type": "STRING"}
        else:
            out[k] = v
    return out


def to_gemini(tools):
    return {"functionDeclarations": [
        {"name": t["name"], "description": t["description"],
         "parameters": _gemini_schema(t["parameters"])} for t in tools]}


FORMATS = {"generic": lambda t: t, "openai": to_openai,
           "anthropic": to_anthropic, "gemini": to_gemini}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--format", choices=list(FORMATS))
    ap.add_argument("--profile")
    args = ap.parse_args()
    tools = build(args.profile)
    if args.format:
        print(json.dumps(FORMATS[args.format](tools),
                         ensure_ascii=False, indent=1))
        return
    outdir = os.path.join(HERE, "schemas")
    os.makedirs(outdir, exist_ok=True)
    for name, fn in FORMATS.items():
        path = os.path.join(outdir, name + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(fn(tools), f, ensure_ascii=False, indent=1)
        print(path, len(tools), "tools")


if __name__ == "__main__":
    main()
