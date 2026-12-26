#!/usr/bin/env python3
"""CODE_SYNTH 程序合成核(代码核,非基因组)。

给输入/输出例子,自底向上枚举搜索小 DSL 整数表达式
(+ - * // % min max abs 一元负号 if-then-else),观测等价剪枝,
候选逐例执行验算。合成程序对规格例子 exact;泛化只对
verify_examples(未见输入)实测成立,没给未见例不承诺泛化。
合成库 synth_library.json:已合成子程序登记复用——name 直取,
且库内 %2、//2 作宏原语加速组合题(库学习)。
域外拒绝:非整数/变量数不一致/例子太少/搜不到,不猜不硬编。
搜索+验算门,不是 AB 基因组;基因组将来只排原语候选。
"""
import json
import os
from itertools import product

HERE = os.path.dirname(os.path.abspath(__file__))
LIBRARY_PATH = os.path.join(HERE, "synth_library.json")


def synth_int(examples, max_size=9, consts=(0, 1, 2, 3), primitives=()):
    """examples: [(inputs_tuple, output)]。返回 (code, size) 或 None。
    primitives: 库宏原语 [(template, fn)],如 ("({} % 2)", f)。"""
    nvars = len(examples[0][0])
    varnames = ["x", "y", "z"][:nvars]
    inputs = [e[0] for e in examples]
    target = tuple(e[1] for e in examples)
    seen = {}
    by_size = {}

    def add(size, code, vals):
        if vals in seen:
            return False
        seen[vals] = (size, code)
        by_size.setdefault(size, []).append((code, vals))
        return True

    for i, v in enumerate(varnames):
        add(1, v, tuple(inp[i] for inp in inputs))
    for c in consts:
        add(1, str(c), tuple(c for _ in inputs))
    if target in seen:
        return seen[target][1], seen[target][0]

    def _div(a, b):
        return None if b == 0 else a // b

    def _mod(a, b):
        return None if b == 0 else a % b

    ops = [("+", lambda a, b: a + b), ("-", lambda a, b: a - b),
           ("*", lambda a, b: a * b), ("//", _div), ("%", _mod)]
    unary = [("abs({})", abs), ("(-{})", lambda a: -a)] + list(primitives)
    for size in range(2, max_size + 1):
        if size % 2 == 0:
            for ca, va in by_size.get(size - 1, []):
                for tmpl, fn in unary:
                    if tmpl.startswith("abs") and ca.startswith("abs("):
                        continue
                    try:
                        vals = tuple(fn(a) for a in va)
                    except Exception:
                        continue
                    if any(v is None or abs(v) > 10 ** 6 for v in vals):
                        continue
                    code = tmpl.format(ca)
                    if vals == target:
                        return code, size
                    add(size, code, vals)
            for sa in range(1, size - 1):
                sb = size - 1 - sa
                if sb < 1:
                    continue
                for (ca, va), (cb, vb) in product(by_size.get(sa, []),
                                                  by_size.get(sb, [])):
                    for name, fn in (("min", min), ("max", max)):
                        vals = tuple(fn(a, b) for a, b in zip(va, vb))
                        code = f"{name}({ca}, {cb})"
                        if vals == target:
                            return code, size
                        add(size, code, vals)
            continue
        for sa in range(1, size - 1):
            sb = size - 1 - sa
            if sb < 1:
                continue
            for (ca, va), (cb, vb) in product(by_size.get(sa, []),
                                              by_size.get(sb, [])):
                for sym, fn in ops:
                    if sym == "*" and (ca in ("0", "1") or cb in ("0", "1")):
                        continue
                    if sym == "+" and (ca == "0" or cb == "0"):
                        continue
                    if sym == "-" and cb == "0":
                        continue
                    vals = tuple(fn(a, b) for a, b in zip(va, vb))
                    if any(v is None or abs(v) > 10 ** 6 for v in vals):
                        continue
                    code = f"({ca} {sym} {cb})"
                    if vals == target:
                        return code, size
                    add(size, code, vals)
        if size >= 5:
            base = [p for s in range(1, size - 3) for p in by_size.get(s, [])]
            guards, seen_g = [], set()
            for (ca, va), (cb, vb) in product(base, base):
                if ca == cb:
                    continue
                for g, gv in ((f"{ca} <= {cb}",
                               tuple(a <= b for a, b in zip(va, vb))),
                              (f"{ca} == {cb}",
                               tuple(a == b for a, b in zip(va, vb)))):
                    if gv in seen_g or all(gv) or not any(gv):
                        continue
                    seen_g.add(gv)
                    guards.append((g, gv))
            for g, gv in guards:
                for (ca, va), (cb, vb) in product(base, base):
                    vals = tuple(a if c else b
                                 for c, a, b in zip(gv, va, vb))
                    if vals == target:
                        return f"({ca} if {g} else {cb})", size
    return None


def make_function(code, nvars):
    args = ",".join(["x", "y", "z"][:nvars])
    src = f"def f({args}):\n    return {code}\n"
    ns = {"__builtins__": {}, "abs": abs, "min": min, "max": max}
    exec(src, ns)
    return src, ns["f"]


def load_library():
    try:
        with open(LIBRARY_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _library_primitives(library):
    """库内已登记的 %2、//2 子程序作宏原语(库学习加速组合题)。"""
    prims = []
    if "x%3" in library or "(x+y)%2" in library:
        prims.append(("({} % 2)", lambda a: a % 2))
    if "x//2" in library:
        prims.append(("({} // 2)", lambda a: a // 2))
    return prims


def _parse_examples(raw, field):
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{field} 须为非空列表 [[[输入...],输出],...]")
    out = []
    for item in raw:
        if isinstance(item, dict):
            inputs, output = item.get("inputs"), item.get("output")
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            inputs, output = item
        else:
            raise ValueError(f"{field} 每例须 [[输入...],输出] 或 "
                             "{inputs,output}")
        if isinstance(inputs, (int,)) and not isinstance(inputs, bool):
            inputs = [inputs]
        if not isinstance(inputs, (list, tuple)) or not inputs:
            raise ValueError(f"{field} 输入须非空整数列表")
        vals = []
        for v in inputs:
            if isinstance(v, bool) or not isinstance(v, int):
                raise ValueError(f"{field} 输入只认整数,域外拒绝:{v!r}")
            if abs(v) > 1000:
                raise ValueError(f"{field} 输入绝对值上限 1000,域外拒绝")
            vals.append(v)
        if isinstance(output, bool) or not isinstance(output, int):
            raise ValueError(f"{field} 输出只认整数,域外拒绝:{output!r}")
        out.append((tuple(vals), output))
    nvars = len(out[0][0])
    if nvars > 3:
        raise ValueError("变量数上限 3(x/y/z),域外拒绝")
    if any(len(i) != nvars for i, _ in out):
        raise ValueError(f"{field} 每例变量数须一致")
    seen = {}
    for inputs, output in out:
        if inputs in seen and seen[inputs] != output:
            raise ValueError(f"例子矛盾:{inputs} 两次输出不同,拒绝硬凑")
        seen[inputs] = output
    return out, nvars


def code_synth(task):
    """中枢调用入口。task 字段:
    examples [[[x],y],...] 合成规格(>=3 例);verify_examples 未见例
    (可选,验算门+CEGIS 反例重搜);apply_inputs [[x],...] 合成后
    顺带求值;name 库内已登记程序名直取复用;max_size 搜索上限
    (默认 9,上限 9);consts 常量集(可选)。"""
    library = load_library()
    name = task.get("name")
    max_size = task.get("max_size", 9)
    if isinstance(max_size, bool) or not isinstance(max_size, int) \
            or not 1 <= max_size <= 9:
        raise ValueError("max_size 须 1..9 整数,域外拒绝")
    consts = task.get("consts", (0, 1, 2, 3))
    if not isinstance(consts, (list, tuple)) or not consts or len(consts) > 8 \
            or any(isinstance(c, bool) or not isinstance(c, int)
                   or abs(c) > 100 for c in consts):
        raise ValueError("consts 须 <=8 个整数常量(|c|<=100),域外拒绝")
    consts = tuple(dict.fromkeys(consts))

    examples, verify = [], []
    nvars = None
    if task.get("examples") is not None:
        examples, nvars = _parse_examples(task["examples"], "examples")
        if len(examples) < 3:
            raise ValueError("examples 至少 3 例,太少欠定拒绝硬凑")
        if len(examples) > 64:
            raise ValueError("examples 上限 64 例,域外拒绝")
    if task.get("verify_examples") is not None:
        verify, vvars = _parse_examples(task["verify_examples"],
                                        "verify_examples")
        if nvars is not None and vvars != nvars:
            raise ValueError("verify_examples 变量数须与 examples 一致")
        nvars = nvars or vvars
        overlap = {i for i, _ in examples} & {i for i, _ in verify}
        if overlap:
            raise ValueError("verify_examples 须为未见输入,与 examples "
                             f"重叠 {sorted(overlap)} 拒绝冒充泛化验算")

    reused = False
    if name is not None:
        if name not in library:
            raise ValueError(f"合成库没有 {name!r},登记名:"
                             + "/".join(sorted(library)) + ";拒绝硬凑")
        entry = library[name]
        code, size = entry["code"], entry["size"]
        if nvars is not None and entry["nvars"] != nvars:
            raise ValueError(f"库程序 {name} 是 {entry['nvars']} 变量,"
                             f"例子 {nvars} 变量,不匹配拒绝")
        nvars = entry["nvars"]
        reused = True
        rounds = 0
    else:
        if not examples:
            raise ValueError("须 examples 合成规格或 name 库内程序名")
        prims = _library_primitives(library)
        spec = list(examples)
        rounds = 0
        code = size = None
        while True:
            rounds += 1
            found = synth_int(spec, max_size=max_size, consts=consts,
                              primitives=prims)
            if not found:
                raise ValueError(
                    f"DSL 内 size<={max_size} 搜不到满足例子的程序,"
                    "域外/超规格拒绝,不硬编")
            code, size = found
            _, f = make_function(code, nvars)
            bad = []
            for inputs, output in verify:
                try:
                    if f(*inputs) != output:
                        bad.append((inputs, output))
                except Exception:
                    bad.append((inputs, output))
            if not bad:
                break
            if rounds >= 6:
                raise ValueError("CEGIS 6 轮仍过不了未见例验算门,拒绝交付")
            spec.append(bad[0])  # 反例加回规格重搜

    src, f = make_function(code, nvars)
    # 验算门:规格例+未见例逐例执行复核才标 verified
    checked = examples + verify
    for inputs, output in checked:
        try:
            got = f(*inputs)
        except Exception as e:
            raise ValueError(f"合成程序在 {inputs} 执行失败:{e},拒绝交付")
        if got != output:
            raise ValueError(f"验算门未过:{inputs} 期望 {output} 得 {got},"
                             "拒绝交付")
    outputs = None
    if task.get("apply_inputs") is not None:
        raw = task["apply_inputs"]
        if not isinstance(raw, list) or len(raw) > 64:
            raise ValueError("apply_inputs 须 <=64 组输入列表")
        outputs = []
        for item in raw:
            if isinstance(item, int) and not isinstance(item, bool):
                item = [item]
            if not isinstance(item, (list, tuple)) \
                    or len(item) != nvars \
                    or any(isinstance(v, bool) or not isinstance(v, int)
                           for v in item):
                raise ValueError(f"apply_inputs 每组须 {nvars} 个整数")
            try:
                outputs.append(f(*item))
            except Exception as e:
                raise ValueError(f"apply 输入 {tuple(item)} 执行失败:{e}")
    return {
        "result": code,
        "code": code,
        "source_code": src,
        "size": size,
        "nvars": nvars,
        "examples_checked": len(examples),
        "heldout_checked": len(verify),
        "heldout_passed": len(verify),
        "cegis_rounds": rounds,
        "library_reused": reused,
        "library_name": name if reused else None,
        "library_size": len(library),
        "outputs": outputs,
        "verified": True,
    }
