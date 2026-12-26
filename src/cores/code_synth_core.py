#!/usr/bin/env python3
"""CODE_SYNTH 程序合成核(代码核,非基因组)。

给输入/输出例子,自底向上枚举搜索小 DSL 程序,观测等价剪枝,
候选逐例执行验算。DSL:
- 整数:+ - * // % min max abs 一元负号,条件分支 if-then-else
  (守卫:<= < >= > == != 比较 + 奇偶 ca%2==0/1);
- 字符串:len/upper/lower/title/strip/反转/首尾/切片/拼接/重复;
- 列表[int]:len/sum/min/max/首尾/sorted/反转/切片/拼接,
  map(翻倍/加一/平方/取负/abs)、filter(偶/奇/正/负/非零)、
  fold(sum/fold_mul/count_even/count_odd/count_pos)、前缀和;
- 谓词(布尔输出):比较六式/成员 in/奇偶与整除3/回文/全称量词
  (all_even/all_odd/all_pos/any_neg)/有序/isdigit/isalpha/isupper/
  islower,布尔 not/and/or 组合。布尔只作输出不作输入。
合成程序对规格例子 exact;泛化只对 verify_examples(未见输入)
实测成立,没给未见例不承诺泛化。CEGIS 反例加回重搜。
整数搜索可 CPU 并行:按顶层算子分片(multiprocessing fork,
bank 经 fork 继承不逐片序列化),workers 参数控制。
合成库 synth_library.json:已合成子程序登记复用(name 直取);
register_name 登记新程序后自动抽宏——跨程序高频单变量子树
抽成宏原语存 _macros,后续合成作一元宏加速(库学习)。
域外拒绝:类型不一致/例子太少/搜不到,不猜不硬编。
搜索+验算门,不是 AB 基因组;基因组将来只排原语候选。
"""
import ast
import json
import os
from itertools import product

HERE = os.path.dirname(os.path.abspath(__file__))
LIBRARY_PATH = os.path.join(HERE, "synth_library.json")
MAX_ABS = 10 ** 6


def _div(a, b):
    return None if b == 0 else a // b


def _mod(a, b):
    return None if b == 0 else a % b


_INT_OPS = [("+", lambda a, b: a + b), ("-", lambda a, b: a - b),
            ("*", lambda a, b: a * b), ("//", _div), ("%", _mod)]
_INT_OP_FN = dict(_INT_OPS)
_INT_OP_FN.update({"min": min, "max": max})


def _macro_fn(template):
    """宏模板 '({} % 2)' -> 一元函数。模板经 AST 白名单校验。"""
    code = template.format("x")
    tree = ast.parse(code, mode="eval")
    allowed = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Call, ast.Name,
               ast.Constant, ast.Load, ast.Add, ast.Sub, ast.Mult,
               ast.FloorDiv, ast.Mod, ast.USub, ast.UAdd)
    for node in ast.walk(tree):
        if not isinstance(node, allowed):
            raise ValueError(f"宏模板含不允许节点:{template}")
        if isinstance(node, ast.Name) and node.id not in ("x", "abs",
                                                         "min", "max"):
            raise ValueError(f"宏模板含不允许名字:{node.id}")
    return make_function(code, 1)[1]


# ---------- 整数搜索(可并行分片) ----------
# fork 并行时 bank 经模块全局继承,分片只传算子与下标区间
_PAR = {}


def _gen_shard(shard):
    """一个分片:顶层算子固定,左操作数取下标区间。
    返回 (hit_code_or_None, [(code, vals), ...]) 分片内观测去重。"""
    kind, op, sa, sb, lo, hi = shard
    by_size = _PAR["by_size"]
    target = _PAR["target"]
    left = by_size.get(sa, [])[lo:hi]
    out, seen_local = [], set()

    seen_global = _PAR.get("seen", ())
    def emit(code, vals):
        if vals == target:
            return code
        if vals in seen_global:
            return None
        if vals not in seen_local:
            seen_local.add(vals)
            out.append((code, vals))
        return None

    if kind == "unary":
        tmpl = op
        fn = _PAR["unary_fn"][tmpl]
        for ca, va in left:
            if tmpl.startswith("abs") and ca.startswith("abs("):
                continue
            try:
                vals = tuple(fn(a) for a in va)
            except Exception:
                continue
            if any(v is None or abs(v) > MAX_ABS for v in vals):
                continue
            hit = emit(tmpl.format(ca), vals)
            if hit:
                return hit, out
        return None, out
    if kind == "if":
        # 分支对先按匹配掩码筛:match_a|match_b 全覆盖才可能,
        # 再找掩码介于 ~match_b 与 match_a 之间的守卫
        base = _PAR["base"]
        match = _PAR["base_match"]
        guards = _PAR["guards"]
        all_mask = _PAR["all_mask"]
        for ai in range(lo, hi):
            ca, va = base[ai]
            ma = match[ai]
            for bi, (cb, vb) in enumerate(base):
                mb = match[bi]
                if ma | mb != all_mask:
                    continue
                for g, gv in guards:
                    if gv & ~ma == 0 and ~gv & ~mb & all_mask == 0:
                        return f"({ca} if {g} else {cb})", out
        return None, out
    # binary: op 为 + - * // % min max
    fn = _INT_OP_FN[op]
    right = by_size.get(sb, [])
    for ca, va in left:
        for cb, vb in right:
            if op == "*" and (ca in ("0", "1") or cb in ("0", "1")):
                continue
            if op == "+" and (ca == "0" or cb == "0"):
                continue
            if op == "-" and cb == "0":
                continue
            if op in ("min", "max") and ca == cb:
                continue
            vals = tuple(fn(a, b) for a, b in zip(va, vb))
            if any(v is None or abs(v) > MAX_ABS for v in vals):
                continue
            code = (f"{op}({ca}, {cb})" if op in ("min", "max")
                    else f"({ca} {op} {cb})")
            hit = emit(code, vals)
            if hit:
                return hit, out
    return None, out


def _shards_for_size(size, by_size, unary_templates, guards, base,
                     workers):
    """按顶层算子分片;并行时左操作数再切块平衡负载。"""
    shards = []

    def split(kind, op, sa, sb, n):
        if n == 0:
            return
        chunks = max(1, workers * 8) if workers > 1 else 1
        step = max(1, (n + chunks - 1) // chunks)
        for lo in range(0, n, step):
            shards.append((kind, op, sa, sb, lo, min(n, lo + step)))

    if size % 2 == 0:
        for tmpl in unary_templates:
            split("unary", tmpl, size - 1, 0, len(by_size.get(size - 1, [])))
        for sa in range(1, size - 1):
            sb = size - 1 - sa
            if sb < 1:
                continue
            for name in ("min", "max"):
                split("binary", name, sa, sb, len(by_size.get(sa, [])))
    else:
        for sa in range(1, size - 1):
            sb = size - 1 - sa
            if sb < 1:
                continue
            for sym, _ in _INT_OPS:
                split("binary", sym, sa, sb, len(by_size.get(sa, [])))
        if guards:
            split("if", "", 0, 0, len(base))
    return shards


def _make_guards(base):
    """守卫掩码集:比较六式由 lt/eq 两掩码派生,掩码集满
    (2^n-2 个非平凡掩码全有)即停,不再扫操作数对。"""
    guards, seen_g = [], set()
    if not base:
        return guards
    n = len(base[0][1])
    all_mask = (1 << n) - 1
    full = (1 << n) - 2

    def push(code, gv):
        if gv and gv != all_mask and gv not in seen_g:
            seen_g.add(gv)
            guards.append((code, gv))

    for ca, va in base:
        for r in (0, 1):
            push(f"({ca}) % 2 == {r}",
                 sum((a % 2 == r) << i for i, a in enumerate(va)))
    for (ca, va), (cb, vb) in product(base, base):
        if len(seen_g) >= full:
            break
        if ca == cb:
            continue
        lt = eq = 0
        for i, (a, b) in enumerate(zip(va, vb)):
            if a < b:
                lt |= 1 << i
            elif a == b:
                eq |= 1 << i
        push(f"{ca} < {cb}", lt)
        push(f"{ca} == {cb}", eq)
        push(f"{ca} <= {cb}", lt | eq)
        push(f"{ca} > {cb}", all_mask & ~(lt | eq))
        push(f"{ca} >= {cb}", all_mask & ~lt)
        push(f"{ca} != {cb}", all_mask & ~eq)
    return guards


def synth_int(examples, max_size=9, consts=(0, 1, 2, 3), primitives=(),
              workers=1):
    """examples: [(inputs_tuple, output)]。返回 (code, size) 或 None。
    primitives: 库宏原语 [(template, fn)];workers>1 按顶层算子
    CPU 分片并行(fork 不可用时自动串行)。"""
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

    unary = [("abs({})", abs), ("(-{})", lambda a: -a)] + list(primitives)
    unary_fn = dict(unary)
    # 并行池逐层重建:fork 子进程只见建池时的 bank 快照,
    # bank 逐层长大,旧池看不见新层
    for size in range(2, max_size + 1):
        guards, base = [], []
        if size % 2 == 1 and size >= 5:
            base = [p for s in range(1, size - 3)
                    for p in by_size.get(s, [])]
            guards = _make_guards(base)
        shards = _shards_for_size(size, by_size, list(unary_fn),
                                  guards, base, workers)
        _PAR.update(by_size=by_size, target=target, unary_fn=unary_fn,
                    guards=guards, base=base,
                    base_match=[sum((v == t) << i
                                     for i, (v, t) in enumerate(zip(vals, target)))
                                for _, vals in base],
                    all_mask=(1 << len(target)) - 1, seen=set(seen))
        results = None
        if workers > 1 and len(shards) > 1:
            try:
                import multiprocessing as mp
                ctx = mp.get_context("fork")
                with ctx.Pool(workers) as pool:
                    results = []
                    for hit, cands in pool.imap_unordered(_gen_shard,
                                                          shards):
                        if hit:
                            pool.terminate()
                            return hit, size
                        results.append((hit, cands))
            except Exception:
                results = None
        if results is None:
            results = [_gen_shard(s) for s in shards]
        for hit, cands in results:
            if hit:
                return hit, size
            for code, vals in cands:
                add(size, code, vals)
    return None


# ---------- 类型化搜索(字符串/列表/fold) ----------
def _fold_mul(xs):
    r = 1
    for v in xs:
        r *= v
    return r


_HELPERS = {
    "abs": abs, "min": min, "max": max, "len": len, "sum": sum,
    "sorted": sorted, "range": range, "fold_mul": _fold_mul,
    "count_even": lambda xs: sum(1 for v in xs if v % 2 == 0),
    "count_odd": lambda xs: sum(1 for v in xs if v % 2 == 1),
    "count_pos": lambda xs: sum(1 for v in xs if v > 0),
    "all": all, "any": any,
}


def make_function(code, nvars):
    args = ",".join(["x", "y", "z"][:nvars])
    src = f"def f({args}):\n    return {code}\n"
    ns = {"__builtins__": {}}
    ns.update(_HELPERS)
    exec(src, ns)
    return src, ns["f"]


def _typed_unary(typ, want_bool=False):
    """(模板, 函数, 输出类型)。模板 {} 为子表达式,可重复出现。
    want_bool 时才生成谓词:布尔无向 int/str/list 的转换,
    输出非布尔时谓词是死路,生成只拖慢搜索。"""
    if typ == "bool":
        return [("(not {})", lambda a: not a, "bool")] if want_bool else []
    if typ == "int":
        out = [("abs({})", abs, "int"), ("(-{})", lambda a: -a, "int")]
        if want_bool:
            out += [("({} % 2 == 0)", lambda a: a % 2 == 0, "bool"),
                    ("({} % 2 == 1)", lambda a: a % 2 == 1, "bool"),
                    ("({} % 3 == 0)", lambda a: a % 3 == 0, "bool")]
        return out
    if typ == "str":
        return [("len({})", len, "int"),
                ("({}).upper()", str.upper, "str"),
                ("({}).lower()", str.lower, "str"),
                ("({}).title()", str.title, "str"),
                ("({}).strip()", str.strip, "str"),
                ("({})[::-1]", lambda s: s[::-1], "str"),
                ("({})[0]", lambda s: s[0] if s else None, "str"),
                ("({})[-1]", lambda s: s[-1] if s else None, "str"),
                ("({})[1:]", lambda s: s[1:], "str"),
                ("({})[:-1]", lambda s: s[:-1], "str")] + (
                [("({} == {}[::-1])", lambda s: s == s[::-1], "bool"),
                 ("({}).isdigit()", str.isdigit, "bool"),
                 ("({}).isalpha()", str.isalpha, "bool"),
                 ("({}).isupper()", str.isupper, "bool"),
                 ("({}).islower()", str.islower, "bool")]
                if want_bool else [])
    if typ == "list":
        return [("len({})", len, "int"), ("sum({})", sum, "int"),
                ("fold_mul({})", _fold_mul, "int"),
                ("count_even({})", _HELPERS["count_even"], "int"),
                ("count_odd({})", _HELPERS["count_odd"], "int"),
                ("count_pos({})", _HELPERS["count_pos"], "int"),
                ("min({})", lambda xs: min(xs) if xs else None, "int"),
                ("max({})", lambda xs: max(xs) if xs else None, "int"),
                ("({})[0]", lambda xs: xs[0] if xs else None, "int"),
                ("({})[-1]", lambda xs: xs[-1] if xs else None, "int"),
                ("sorted({})", lambda xs: tuple(sorted(xs)), "list"),
                ("({})[::-1]", lambda xs: tuple(reversed(xs)), "list"),
                ("({})[1:]", lambda xs: xs[1:], "list"),
                ("({})[:-1]", lambda xs: xs[:-1], "list"),
                ("[v * 2 for v in {}]",
                 lambda xs: tuple(v * 2 for v in xs), "list"),
                ("[v + 1 for v in {}]",
                 lambda xs: tuple(v + 1 for v in xs), "list"),
                ("[v * v for v in {}]",
                 lambda xs: tuple(v * v for v in xs), "list"),
                ("[-v for v in {}]",
                 lambda xs: tuple(-v for v in xs), "list"),
                ("[abs(v) for v in {}]",
                 lambda xs: tuple(abs(v) for v in xs), "list"),
                ("[v for v in {} if v % 2 == 0]",
                 lambda xs: tuple(v for v in xs if v % 2 == 0), "list"),
                ("[v for v in {} if v % 2 == 1]",
                 lambda xs: tuple(v for v in xs if v % 2 == 1), "list"),
                ("[v for v in {} if v > 0]",
                 lambda xs: tuple(v for v in xs if v > 0), "list"),
                ("[v for v in {} if v < 0]",
                 lambda xs: tuple(v for v in xs if v < 0), "list"),
                ("[v for v in {} if v != 0]",
                 lambda xs: tuple(v for v in xs if v != 0), "list"),
                ("[sum(({})[:i + 1]) for i in range(len({}))]",
                 lambda xs: tuple(sum(xs[:i + 1])
                                  for i in range(len(xs))), "list")] + (
                [("({} == {}[::-1])", lambda xs: xs == xs[::-1], "bool"),
                 ("all(v % 2 == 0 for v in {})",
                  lambda xs: all(v % 2 == 0 for v in xs), "bool"),
                 ("all(v % 2 == 1 for v in {})",
                  lambda xs: all(v % 2 == 1 for v in xs), "bool"),
                 ("all(v > 0 for v in {})",
                  lambda xs: all(v > 0 for v in xs), "bool"),
                 ("any(v < 0 for v in {})",
                  lambda xs: any(v < 0 for v in xs), "bool"),
                 ("all({}[i] <= {}[i + 1] "
                  "for i in range(len({}) - 1))",
                  lambda xs: all(xs[i] <= xs[i + 1]
                                 for i in range(len(xs) - 1)), "bool")]
                if want_bool else [])
    return []


def _val_ok(typ, vals):
    for v in vals:
        if v is None:
            return False
        if typ == "int" and abs(v) > MAX_ABS:
            return False
        if typ == "str" and len(v) > 128:
            return False
        if typ == "list" and (len(v) > 64
                              or any(abs(e) > MAX_ABS for e in v)):
            return False
    return True


def synth_typed(examples, in_types, out_type, max_size=9,
                consts=(0, 1, 2, 3)):
    """类型化枚举:变量/常量终端,一元(map/filter/fold/字符串),
    二元(整数算术/拼接/重复),条件分支(整数守卫)。"""
    nvars = len(in_types)
    varnames = ["x", "y", "z"][:nvars]
    inputs = [e[0] for e in examples]
    target = tuple(e[1] for e in examples)
    seen = {}
    by_size = {}

    def add(size, code, vals, typ):
        key = (typ, vals)
        if key in seen:
            return None
        seen[key] = (size, code)
        by_size.setdefault(size, []).append((code, vals, typ))
        if typ == out_type and vals == target:
            return code, size
        return None

    for i, v in enumerate(varnames):
        r = add(1, v, tuple(inp[i] for inp in inputs), in_types[i])
        if r:
            return r
    for c in consts:
        r = add(1, str(c), tuple(c for _ in inputs), "int")
        if r:
            return r
    for s in ("", " "):
        r = add(1, repr(s), tuple(s for _ in inputs), "str")
        if r:
            return r
    r = add(1, "[]", tuple(() for _ in inputs), "list")
    if r:
        return r
    if out_type == "bool":
        for b in (True, False):
            r = add(1, str(b), tuple(b for _ in inputs), "bool")
            if r:
                return r

    for size in range(2, max_size + 1):
        if len(seen) > 80000:
            return None
        # 一元:size = 1 + sa
        for code, vals, typ in list(by_size.get(size - 1, [])):
            for tmpl, fn, otyp in _typed_unary(typ, out_type == "bool"):
                try:
                    new = tuple(fn(v) for v in vals)
                    new_code = tmpl.format(
                        *([code] * tmpl.count("{}")))
                except Exception:
                    continue
                if not _val_ok(otyp, new):
                    continue
                r = add(size, new_code, new, otyp)
                if r:
                    return r
        # 二元:size = 1 + sa + sb
        for sa in range(1, size - 1):
            sb = size - 1 - sa
            if sb < 1:
                continue
            for (ca, va, ta), (cb, vb, tb) in product(
                    by_size.get(sa, []), by_size.get(sb, [])):
                cands = []
                if ta == tb == "int":
                    for sym, fn in _INT_OPS:
                        if sym == "*" and (ca in ("0", "1")
                                           or cb in ("0", "1")):
                            continue
                        if sym == "+" and (ca == "0" or cb == "0"):
                            continue
                        if sym == "-" and cb == "0":
                            continue
                        cands.append((f"({ca} {sym} {cb})",
                                      tuple(fn(a, b)
                                            for a, b in zip(va, vb)),
                                      "int"))
                    for name in ("min", "max"):
                        if ca != cb:
                            fn = min if name == "min" else max
                            cands.append((f"{name}({ca}, {cb})",
                                          tuple(fn(a, b) for a, b
                                                in zip(va, vb)), "int"))
                elif ta == tb and ta in ("str", "list"):
                    cands.append((f"({ca} + {cb})",
                                  tuple(a + b for a, b in zip(va, vb)),
                                  ta))
                elif ta in ("str", "list") and tb == "int":
                    if all(0 <= b <= 5 for b in vb):
                        cands.append((f"({ca} * {cb})",
                                      tuple(a * b for a, b in zip(va, vb)),
                                      ta))
                elif ta == "int" and tb in ("str", "list"):
                    if all(0 <= a <= 5 for a in va):
                        cands.append((f"({ca} * {cb})",
                                      tuple(a * b for a, b in zip(va, vb)),
                                      tb))
                if out_type == "bool" and ca != cb:
                    if ta == tb and ta in ("int", "str", "list"):
                        for sym, fn in (("<", lambda a, b: a < b),
                                        ("<=", lambda a, b: a <= b),
                                        (">", lambda a, b: a > b),
                                        (">=", lambda a, b: a >= b),
                                        ("==", lambda a, b: a == b),
                                        ("!=", lambda a, b: a != b)):
                            cands.append(
                                (f"({ca} {sym} {cb})",
                                 tuple(fn(a, b)
                                       for a, b in zip(va, vb)),
                                 "bool"))
                    elif ta == tb == "bool":
                        for sym, fn in (("and", lambda a, b: a and b),
                                        ("or", lambda a, b: a or b),
                                        ("==", lambda a, b: a == b),
                                        ("!=", lambda a, b: a != b)):
                            if ca < cb:  # 对称式只生成一遍
                                cands.append(
                                    (f"({ca} {sym} {cb})",
                                     tuple(fn(a, b)
                                           for a, b in zip(va, vb)),
                                     "bool"))
                    if (ta == "int" and tb == "list") or \
                            (ta == tb == "str"):
                        cands.append((f"({ca} in {cb})",
                                      tuple(a in b
                                            for a, b in zip(va, vb)),
                                      "bool"))
                for code, vals, typ in cands:
                    if not _val_ok(typ, vals):
                        continue
                    r = add(size, code, vals, typ)
                    if r:
                        return r
        # 条件分支:整数守卫 + 同类型分支(名义 size)
        if size >= 5:
            int_base = [(c, v) for s in range(1, size - 3)
                        for c, v, t in by_size.get(s, []) if t == "int"]
            branches = [p for s in range(1, size - 3)
                        for p in by_size.get(s, [])]
            guards = _make_guards(int_base)
            all_mask = (1 << len(target)) - 1
            cand = [(c, v, sum((e == t) << i for i, e in enumerate(v)))
                    for c, v, t in branches if t == out_type]
            for ca, va, ma in cand:
                for cb, vb, mb in cand:
                    if ma | mb != all_mask:
                        continue
                    for g, gv in guards:
                        if gv & ~ma == 0 and ~gv & ~mb & all_mask == 0:
                            return f"({ca} if {g} else {cb})", size
    return None


# ---------- 合成库与自动抽宏 ----------
def load_library(path=None):
    try:
        with open(path or LIBRARY_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def extract_macros(library):
    """跨程序高频单变量子树抽宏:子树节点数 3..6、只含变量 x
    (单变量程序)或任一单变量(改名为 x),出现在 >=2 个程序。
    返回 [{template, freq, nodes}] 按 freq/节点数降序,上限 12。"""
    from collections import Counter
    freq = Counter()
    for name, entry in library.items():
        if name.startswith("_") or not isinstance(entry, dict):
            continue
        code = entry.get("code", "")
        try:
            tree = ast.parse(code, mode="eval")
        except SyntaxError:
            continue
        in_prog = set()
        for node in ast.walk(tree):
            if not isinstance(node, (ast.BinOp, ast.UnaryOp, ast.Call)):
                continue
            nodes = sum(1 for _ in ast.walk(node))
            if not 3 <= nodes <= 6:
                continue
            names = {n.id for n in ast.walk(node)
                      if isinstance(n, ast.Name)}
            vars_ = names - {"abs", "min", "max"}
            if len(vars_) != 1:
                continue
            var = next(iter(vars_))
            tmpl = ast.unparse(node)
            if var != "x":
                tmpl = ast.unparse(_Rename(var, "x").visit(
                    ast.parse(tmpl, mode="eval")))
            # 模板化:变量 x 换 {}
            tmpl = _template_of(tmpl)
            if tmpl:
                in_prog.add((tmpl, nodes))
        for tmpl, nodes in in_prog:
            freq[(tmpl, nodes)] += 1
    macros = [{"template": t, "freq": f, "nodes": n}
              for (t, n), f in freq.items() if f >= 2]
    macros.sort(key=lambda m: (-m["freq"], -m["nodes"], m["template"]))
    return macros[:12]


class _Rename(ast.NodeTransformer):
    def __init__(self, old, new):
        self.old, self.new = old, new

    def visit_Name(self, node):
        if node.id == self.old:
            node.id = self.new
        return node


def _template_of(code):
    """'x % 2' -> '({} % 2)';校验宏白名单,不过返回 None。"""
    try:
        _macro_fn("({})".format(code.replace("x", "{}")))
    except Exception:
        return None
    # 只替换独立变量 x(词边界),避免误伤函数名
    import re
    body = re.sub(r"\bx\b", "{}", code)
    return "({})".format(body)


def _library_primitives(library):
    """库宏原语:_macros 自动抽的 + 旧 %2//2 登记子程序。"""
    prims, seen_t = [], set()
    for m in library.get("_macros", []):
        tmpl = m.get("template") if isinstance(m, dict) else None
        if tmpl and tmpl not in seen_t:
            try:
                prims.append((tmpl, _macro_fn(tmpl)))
                seen_t.add(tmpl)
            except Exception:
                continue
    if "x%3" in library or "(x+y)%2" in library:
        if "({} % 2)" not in seen_t:
            prims.append(("({} % 2)", lambda a: a % 2))
    if "x//2" in library and "({} // 2)" not in seen_t:
        prims.append(("({} // 2)", lambda a: a // 2))
    return prims


def _save_library(library, path):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(library, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


# ---------- 例子解析(类型化) ----------
def _type_of(v):
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, str):
        return "str"
    if isinstance(v, list) and all(isinstance(e, int)
                                   and not isinstance(e, bool)
                                   for e in v):
        return "list"
    return None


def _check_value(v, field):
    t = _type_of(v)
    if t is None:
        raise ValueError(f"{field} 只认整数/字符串/整数列表/布尔输出,域外拒绝:{v!r}")
    if t == "int" and abs(v) > 1000:
        raise ValueError(f"{field} 整数绝对值上限 1000,域外拒绝")
    if t == "str" and len(v) > 64:
        raise ValueError(f"{field} 字符串长度上限 64,域外拒绝")
    if t == "list" and (len(v) > 32 or any(abs(e) > 1000 for e in v)):
        raise ValueError(f"{field} 列表上限 32 元/元素绝对值 1000,域外拒绝")
    return t


def _internal(v):
    return tuple(v) if isinstance(v, list) else v


def _external(v):
    return list(v) if isinstance(v, tuple) else v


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
        if not isinstance(inputs, (list, tuple)) or not inputs:
            # 单输入简写:输入本身是标量/字符串时包一层;
            # 列表输入须写 [[...]] 明确包层,不猜
            if _type_of(inputs) in ("int", "str"):
                inputs = [inputs]
            else:
                raise ValueError(f"{field} 输入须非空列表")
        in_types = [_check_value(v, field) for v in inputs]
        if "bool" in in_types:
            raise ValueError(f"{field} 输入不认布尔,域外拒绝")
        out_type = _check_value(output, field)
        out.append((tuple(_internal(v) for v in inputs),
                    _internal(output), in_types, out_type))
    nvars = len(out[0][0])
    if nvars > 3:
        raise ValueError("变量数上限 3(x/y/z),域外拒绝")
    in_types, out_type = out[0][2], out[0][3]
    for inputs, output, it, ot in out:
        if len(inputs) != nvars or it != in_types or ot != out_type:
            raise ValueError(f"{field} 每例变量数与类型须一致")
    seen = {}
    pairs = []
    for inputs, output, _, _ in out:
        if inputs in seen and seen[inputs] != output:
            raise ValueError(f"例子矛盾:{inputs} 两次输出不同,拒绝硬凑")
        seen[inputs] = output
        pairs.append((inputs, output))
    return pairs, nvars, in_types, out_type


def code_synth(task):
    """中枢调用入口。task 字段:
    examples [[[输入...],输出],...] 合成规格(>=3 例,输入整数/
    字符串/整数列表,输出可为布尔谓词);verify_examples 未见例(可选,验算门
    +CEGIS);apply_inputs [[输入...],...] 合成后顺带求值;
    name 库内已登记程序名直取复用;register_name 合成后登记进
    合成库并自动抽宏;workers 整数搜索 CPU 分片数(1..8,默认1);
    max_size 搜索上限(默认 9,上限 9);consts 整数常量集;
    library_path 合成库路径(可选,默认 cores/synth_library.json)。"""
    lib_path = task.get("library_path") or LIBRARY_PATH
    if not isinstance(lib_path, str):
        raise ValueError("library_path 须字符串")
    library = load_library(lib_path)
    name = task.get("name")
    register_name = task.get("register_name")
    if register_name is not None and (
            not isinstance(register_name, str)
            or not 1 <= len(register_name) <= 64
            or register_name.startswith("_")):
        raise ValueError("register_name 须 1..64 字符且不以 _ 开头")
    workers = task.get("workers", 1)
    if isinstance(workers, bool) or not isinstance(workers, int) \
            or not 1 <= workers <= 8:
        raise ValueError("workers 须 1..8 整数,域外拒绝")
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
    nvars = in_types = out_type = None
    if task.get("examples") is not None:
        examples, nvars, in_types, out_type = _parse_examples(
            task["examples"], "examples")
        if len(examples) < 3:
            raise ValueError("examples 至少 3 例,太少欠定拒绝硬凑")
        if len(examples) > 64:
            raise ValueError("examples 上限 64 例,域外拒绝")
    if task.get("verify_examples") is not None:
        verify, vvars, vit, vot = _parse_examples(task["verify_examples"],
                                                  "verify_examples")
        if nvars is not None and (vvars != nvars or vit != in_types
                                  or vot != out_type):
            raise ValueError("verify_examples 变量数与类型须与 examples 一致")
        nvars = nvars or vvars
        in_types = in_types or vit
        out_type = out_type or vot
        overlap = {i for i, _ in examples} & {i for i, _ in verify}
        if overlap:
            raise ValueError("verify_examples 须为未见输入,与 examples "
                             f"重叠 {sorted(map(str, overlap))} "
                             "拒绝冒充泛化验算")

    reused = False
    if name is not None:
        if name not in library or name.startswith("_"):
            raise ValueError(f"合成库没有 {name!r},登记名:"
                             + "/".join(sorted(
                                 k for k in library
                                 if not k.startswith("_")))
                             + ";拒绝硬凑")
        entry = library[name]
        code, size = entry["code"], entry["size"]
        if nvars is not None and entry["nvars"] != nvars:
            raise ValueError(f"库程序 {name} 是 {entry['nvars']} 变量,"
                             f"例子 {nvars} 变量,不匹配拒绝")
        nvars = entry["nvars"]
        in_types = in_types or entry.get("in_types") or ["int"] * nvars
        out_type = out_type or entry.get("out_type") or "int"
        reused = True
        rounds = 0
    else:
        if not examples:
            raise ValueError("须 examples 合成规格或 name 库内程序名")
        prims = _library_primitives(library)
        spec = list(examples)
        rounds = 0
        code = size = None
        all_int = out_type == "int" and all(t == "int" for t in in_types)
        while True:
            rounds += 1
            if all_int:
                found = synth_int(spec, max_size=max_size, consts=consts,
                                  primitives=prims, workers=workers)
            else:
                found = synth_typed(spec, in_types, out_type,
                                    max_size=max_size, consts=consts)
            if not found:
                raise ValueError(
                    f"DSL 内 size<={max_size} 搜不到满足例子的程序,"
                    "域外/超规格拒绝,不硬编")
            code, size = found
            _, f = make_function(code, nvars)
            bad = []
            for inputs, output in verify:
                try:
                    got = f(*[_external(v) for v in inputs])
                    if _internal(got) != output:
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
    for inputs, output in examples + verify:
        try:
            got = f(*[_external(v) for v in inputs])
        except Exception as e:
            raise ValueError(f"合成程序在 {inputs} 执行失败:{e},拒绝交付")
        if _internal(got) != output:
            raise ValueError(f"验算门未过:{inputs} 期望 {output} 得 {got},"
                             "拒绝交付")
    outputs = None
    if task.get("apply_inputs") is not None:
        raw = task["apply_inputs"]
        if not isinstance(raw, list) or len(raw) > 64:
            raise ValueError("apply_inputs 须 <=64 组输入列表")
        outputs = []
        for item in raw:
            if not isinstance(item, (list, tuple)):
                if _type_of(item) in ("int", "str"):
                    item = [item]
                else:
                    raise ValueError("apply_inputs 每组须输入列表")
            if len(item) != nvars or [_type_of(v) for v in item] != in_types:
                raise ValueError(
                    f"apply_inputs 每组须 {nvars} 个 {in_types} 类型输入")
            try:
                outputs.append(_external(f(*item)))
            except Exception as e:
                raise ValueError(f"apply 输入 {tuple(item)} 执行失败:{e}")

    registered = None
    macros = []
    if register_name is not None and not reused:
        library[register_name] = {
            "code": code, "size": size, "nvars": nvars,
            "in_types": in_types, "out_type": out_type,
            "source": "synthesis_search",
            "heldout": f"{len(verify)}/{len(verify)}",
        }
        macros = extract_macros(library)
        if macros:
            library["_macros"] = macros
        _save_library(library, lib_path)
        registered = register_name

    return {
        "result": code,
        "code": code,
        "source_code": src,
        "size": size,
        "nvars": nvars,
        "in_types": in_types,
        "out_type": out_type,
        "examples_checked": len(examples),
        "heldout_checked": len(verify),
        "heldout_passed": len(verify),
        "cegis_rounds": rounds,
        "workers": workers,
        "library_reused": reused,
        "library_name": name if reused else None,
        "library_size": len([k for k in library
                             if not k.startswith("_")]),
        "registered_name": registered,
        "macros_extracted": macros,
        "outputs": outputs,
        "verified": True,
    }
