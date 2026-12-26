#!/usr/bin/env python3
"""skill 编译为任务图模板(2026-12-26 落地,协议第14节 skill 一侧)。

skill 分两类:开放打法留散文;能精确化的部分在 SKILL.md 里声明一个
```coreshell-template JSON 块,本编译器把它校验+实例化成 task_graph
可直接执行的任务图规格。编译器不解读散文——散文里没声明成模板的
步骤不会被猜成节点;没有模板块的 skill 明说不可编译,继续当散文用。

模板格式:
  {"params": {"values": {"type": "array", "required": true},
              "title":  {"type": "string", "default": "报告"}},
   "budget": {"max_cost": 100},
   "nodes": [ task_graph 节点,参数以 {"$param": "values"} 整值引用
              (保类型)或字符串内 {{title}} 占位(转文本) ]}

校验(编译期全拦,不等运行期):
  参数声明类型/必填/枚举/默认值;未知参数、身份字段(caller/grants/
  profile/op)冒充参数拒绝——身份只由宿主定,skill 不能带。
  节点 id 不重、kind 只认 core/model/tool、core 的 op 必须在
  registry 登记(或中枢 QUOTE)、depends_on 存在且无环、
  $ref/{node.field} 只能引 depends_on 里的上游、accept 键白名单、
  fallbacks 与主节点同 kind。未声明的 $param/{{param}} 拒绝;
  声明了却没被任何节点用到的参数拒绝(模板写错了,不静默留着)。

产物:{ok, spec(task_graph 规格), provenance{skill 名/散文哈希/
模板哈希/参数哈希/预期 coreness}}。散文哈希进 provenance:散文改了
而模板没改,哈希对不上就看得见,模板不会悄悄落后于散文。
"""
import copy
import hashlib
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
_TYPES = {"string": str, "number": (int, float), "integer": int,
          "boolean": bool, "array": list, "object": dict}
_IDENTITY = {"caller", "grants", "profile", "op"}
_ACCEPT_KEYS = {"contains", "equals", "regex", "min_length", "verified"}
_TEMPLATE_RE = re.compile(r"```coreshell-template\s*\n(.*?)```", re.S)
_PLACEHOLDER_RE = re.compile(r"\{\{(\w+)\}\}")
_REF_TEXT_RE = re.compile(r"\{(\w+)\.(\w+)\}")


def _hash(obj):
    if isinstance(obj, str):
        return hashlib.sha256(obj.encode()).hexdigest()[:16]
    return hashlib.sha256(json.dumps(
        obj, ensure_ascii=False, sort_keys=True,
        default=str).encode()).hexdigest()[:16]


def _registry_ops():
    with open(os.path.join(HERE, "registry.json"), encoding="utf-8") as f:
        ops = {c["id"] for c in json.load(f)["cores"]}
    return ops | {"QUOTE"}  # 中枢 QUOTE 未单登记,QUOTE_CODE 在册


def parse_skill(text):
    """拆 SKILL.md:frontmatter name/description、散文、模板块。
    返回 {name, description, prose, template|None, error|None}。"""
    name = description = None
    body = text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end > 0:
            for line in text[3:end].splitlines():
                m = re.match(r"(name|description)\s*:\s*(.+)", line.strip())
                if m:
                    if m.group(1) == "name":
                        name = m.group(2).strip().strip("\"'")
                    else:
                        description = m.group(2).strip().strip("\"'")
            body = text[end + 4:]
    blocks = _TEMPLATE_RE.findall(body)
    if len(blocks) > 1:
        return {"name": name, "description": description, "prose": body,
                "template": None,
                "error": f"coreshell-template 块有 {len(blocks)} 个,只许一个"}
    template = None
    if blocks:
        try:
            template = json.loads(blocks[0])
        except json.JSONDecodeError as e:
            return {"name": name, "description": description,
                    "prose": body, "template": None,
                    "error": f"模板块 JSON 解析失败:{e}"}
    prose = _TEMPLATE_RE.sub("", body).strip()
    return {"name": name, "description": description, "prose": prose,
            "template": template, "error": None}


def _check_params(decl, given):
    """返回 (resolved, error)。resolved 含默认值。"""
    if not isinstance(decl, dict):
        return None, "params 声明须是对象"
    for k in given:
        if k in _IDENTITY:
            return None, (f"参数 {k!r} 是身份字段,skill 不能带;"
                          "身份只由宿主定")
        if k not in decl:
            return None, f"未知参数 {k!r},模板只声明了 {sorted(decl)}"
    resolved = {}
    for k, spec in decl.items():
        if k in _IDENTITY:
            return None, f"模板声明了身份参数 {k!r},拒绝编译"
        if not isinstance(spec, dict) or spec.get("type") not in _TYPES:
            return None, f"参数 {k!r} 声明缺合法 type{sorted(_TYPES)}"
        if k in given:
            v = given[k]
        elif "default" in spec:
            v = copy.deepcopy(spec["default"])
        elif spec.get("required"):
            return None, f"必填参数 {k!r} 没给"
        else:
            continue
        t = _TYPES[spec["type"]]
        if isinstance(v, bool) and spec["type"] in ("number", "integer"):
            return None, f"参数 {k!r} 须是 {spec['type']},给了 bool"
        if not isinstance(v, t):
            return None, (f"参数 {k!r} 须是 {spec['type']},"
                          f"给了 {type(v).__name__}")
        if "enum" in spec and v not in spec["enum"]:
            return None, f"参数 {k!r}={v!r} 不在枚举 {spec['enum']} 内"
        resolved[k] = v
    return resolved, None


def _substitute(value, params, used):
    """$param 整值保类型;{{param}} 文本占位。返回 (value, error)。"""
    if isinstance(value, dict) and set(value) == {"$param"}:
        k = value["$param"]
        if k not in params:
            return None, f"引用了未声明/未给值的参数 {k!r}"
        used.add(k)
        return copy.deepcopy(params[k]), None
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            out[k], err = _substitute(v, params, used)
            if err:
                return None, err
        return out, None
    if isinstance(value, list):
        out = []
        for v in value:
            nv, err = _substitute(v, params, used)
            if err:
                return None, err
            out.append(nv)
        return out, None
    if isinstance(value, str):
        err = []

        def sub(m):
            k = m.group(1)
            if k not in params:
                err.append(k)
                return m.group(0)
            used.add(k)
            return str(params[k])

        out = _PLACEHOLDER_RE.sub(sub, value)
        if err:
            return None, f"引用了未声明/未给值的参数 {err[0]!r}"
        return out, None
    return value, None


def _refs_in(value, acc):
    if isinstance(value, dict):
        if set(value) == {"$ref"}:
            acc.add(str(value["$ref"]).partition(".")[0])
            return
        for v in value.values():
            _refs_in(v, acc)
    elif isinstance(value, list):
        for v in value:
            _refs_in(v, acc)
    elif isinstance(value, str):
        for m in _REF_TEXT_RE.finditer(value):
            acc.add(m.group(1))


def compile_skill(text, params=None, task_id=None):
    """SKILL.md 文本 + 参数 -> {ok, spec, provenance} 或 {ok:False,error}。"""
    parsed = parse_skill(text)
    if parsed["error"]:
        return {"ok": False, "error": parsed["error"]}
    if parsed["template"] is None:
        return {"ok": False,
                "error": "无 coreshell-template 块:这是散文 skill,"
                         "不编译、不猜步骤;能精确化的部分先声明成模板"}
    tpl = parsed["template"]
    if not isinstance(tpl, dict) or not isinstance(tpl.get("nodes"), list) \
            or not tpl["nodes"]:
        return {"ok": False, "error": "模板须含非空 nodes 数组"}
    resolved, err = _check_params(tpl.get("params") or {}, params or {})
    if err:
        return {"ok": False, "error": err}
    nodes, used = [], set()
    for raw in tpl["nodes"]:
        node, err = _substitute(raw, resolved, used)
        if err:
            return {"ok": False, "error": err}
        nodes.append(node)
    unused = set(resolved) - used
    if unused:
        return {"ok": False,
                "error": f"参数 {sorted(unused)} 声明了却没被任何节点用到,"
                         "模板写错了,拒绝静默留着"}
    ids = [n.get("id") for n in nodes]
    if len(set(ids)) != len(ids) or not all(isinstance(i, str) and i
                                            for i in ids):
        return {"ok": False, "error": f"节点 id 须是非空字符串且不重:{ids}"}
    ops = _registry_ops()
    for n in nodes:
        kind = n.get("kind")
        if kind not in ("core", "model", "tool"):
            return {"ok": False,
                    "error": f"节点 {n['id']} kind {kind!r} 不认,"
                             "只认 core/model/tool"}
        deps = n.get("depends_on") or []
        for d in deps:
            if d not in ids:
                return {"ok": False,
                        "error": f"节点 {n['id']} 依赖不存在的 {d}"}
        refs = set()
        _refs_in({k: v for k, v in n.items()
                  if k not in ("id", "depends_on", "accept")}, refs)
        stray = refs - set(deps)
        if stray:
            return {"ok": False,
                    "error": f"节点 {n['id']} 引用了未声明依赖的上游 "
                             f"{sorted(stray)},$ref 只能引 depends_on"}
        if n.get("accept") is not None:
            bad = set(n["accept"]) - _ACCEPT_KEYS
            if bad:
                return {"ok": False,
                        "error": f"节点 {n['id']} accept 键 {sorted(bad)} "
                                 f"不在白名单 {sorted(_ACCEPT_KEYS)}"}
        for att in [n] + list(n.get("fallbacks") or []):
            if att.get("kind") != kind:
                return {"ok": False,
                        "error": f"节点 {n['id']} fallback kind 与主节点不同"}
            if kind == "core":
                op = (att.get("task") or {}).get("op")
                if op not in ops:
                    return {"ok": False,
                            "error": f"节点 {n['id']} op {op!r} 不在 registry "
                                     f"{len(ops)} 个登记内,拒绝编译出假核"}
            elif kind == "model" and not att.get("model"):
                return {"ok": False,
                        "error": f"节点 {n['id']} model 节点没写 model 名"}
            elif kind == "tool" and not att.get("tool"):
                return {"ok": False,
                        "error": f"节点 {n['id']} tool 节点没写 tool 名"}
    # 环检查(与 task_graph 同口径,编译期先拦)
    by_id = {n["id"]: n for n in nodes}
    state = {}

    def visit(nid):
        if state.get(nid) == 2:
            return True
        if state.get(nid) == 1:
            return False
        state[nid] = 1
        if not all(visit(d) for d in by_id[nid].get("depends_on") or []):
            return False
        state[nid] = 2
        return True

    if not all(visit(i) for i in ids):
        return {"ok": False, "error": "任务图有环,拒绝编译"}
    core_n = sum(1 for n in nodes if n["kind"] == "core")
    spec = {"id": task_id or f"skill:{parsed['name'] or 'unnamed'}",
            "goal": parsed["description"] or parsed["name"] or "",
            "nodes": nodes}
    if tpl.get("budget"):
        spec["budget"] = tpl["budget"]
    return {"ok": True, "spec": spec,
            "provenance": {
                "skill": parsed["name"],
                "prose_hash": _hash(parsed["prose"]),
                "template_hash": _hash(tpl),
                "params_hash": _hash(resolved),
                "expected_coreness": {
                    "core_nodes": core_n, "total_nodes": len(nodes),
                    "core_share": round(core_n / len(nodes), 4)}}}
