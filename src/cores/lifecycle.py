#!/usr/bin/env python3
"""核生命周期受控接口(2026-12-26 用户批准落地)。

四步:propose(提议)-> verify(壳自动验)-> register(登记新版本)
     -> deprecate(停用)/rollback(回滚旧版)。

权责写死:
  提议权在调度模型(operator/owner 可 propose,viewer/external 拒);
  登记权在壳的验算门(verify 全过才许 register);
  停用/回滚权在 owner。副作用 none/read 的核 verify 过后可自动登记;
  reversible_write 须 owner 批准或 grants 点名;irreversible_write/
  physical 必须 owner 显式批准,不自动。身份由调用方(启动参数/本地
  进程)定,payload 自报身份在协议层已拒(见 native_protocol)。

实现形态三类,安全边界如实:
  table  声明式查表(key_field 查 table,查无拒绝)——无代码执行。
  expr   受限算术表达式(AST 白名单,只认数字字段与 +-*/%** 括号
         与 abs/min/max/round/sqrt)——无代码执行。
  python 提议方 Python 代码,永不在壳进程内 exec:每次调用/验算都进
         沙箱子进程:Linux 用 bwrap(--unshare-all 无网络、只读
         /usr 与 /lib、/tmp tmpfs、home 不可见),macOS 用
         sandbox-exec Seatbelt profile(deny default、无网络、只读
         系统目录、只写临时目录、home 不可见)。真 Mac 实测
         (macOS 26.5,2026-12-26)sandbox-exec 返回 sandbox_apply
         Operation not permitted rc=71,系统层不允许;WorkBuddy 拉起
         的 MCP 进程里 sandbox-exec 真生效时,旧 profile 挡 Home 下
         Python 解释器与标准库致 runner SIGABRT rc=-6(真机实测)。
         profile 现放行当前解释器真实路径与标准库只读,回退条件
         覆盖 rc71/sandbox_apply/负返回码(信号杀),任一触发 macOS
         自动回退受限子进程:独立子进程、import 白名单、audit
         hook 拦 open 写/socket/subprocess/os.system、cwd 临时
         目录、环境清空、rlimit、2 秒超时。受限子进程隔离弱于
         bwrap/Seatbelt,如实标注;side_effect 分级照旧,
         physical/irreversible 仍 owner 批准。加 rlimit、超时、
         输出上限、import 白名单。
  其它形态(任意二进制/联网服务/常驻进程)不支持,明说。

登记:registry.json 写当前版条目,旧版存 lifecycle_store/versions/
保留可回滚;schema 四格式自动重生成;事件流记 lifecycle 事件
(caller/版本/提议哈希)。停用只 enabled=false,不抹除历史与旧版。
trust 后验按 (op,route,version) 隔离,旧版证据不冒充新版。

任务级版本钉住(2026-12-26 用户批准):任务图/code mode 开始时快照
所涉核版本,整条任务钉住快照版,中途 register 新版不影响在跑任务,
新任务才用新版;单次 call 解析当前版不变。安全例外:deprecate 与
rollback 是安全动作,立即生效——两者递增 safety_epoch,钉住任务见
epoch 变化即按当前状态走(停用明确拒绝,回滚用回滚版),不许借钉版
绕过停用。register 不递增 epoch。理由:登记新版是能力演进,在跑任务
口径一致优先;停用/回滚是 owner 的止损动作,一致性让位于安全。
"""
import ast
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import platform
import sysconfig
import tempfile
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from permissions import LEVELS  # noqa: E402

PROVENANCES = ("code", "lookup", "compiled", "trained", "evolved",
               "distilled")
ROLES = ("exact", "approximate")
IMPL_KINDS = ("table", "expr", "python")
OP_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,31}$")
CALL_TIMEOUT_S = 2.0
MAX_OUTPUT_BYTES = 65536
MAX_CODE_BYTES = 65536


def root():
    return os.environ.get("CORESHELL_LIFECYCLE_ROOT",
                          os.path.join(HERE, "lifecycle_store"))


def registry_path():
    return os.environ.get("CORESHELL_REGISTRY",
                          os.path.join(HERE, "registry.json"))


def schemas_dir():
    return os.environ.get("CORESHELL_SCHEMAS_DIR",
                          os.path.join(HERE, "schemas"))


def _hash(obj):
    return hashlib.sha256(json.dumps(
        obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _emit(kind, op, caller, **extra):
    try:
        from event_stream import emit
        emit("lifecycle", op=op, route="lifecycle", ok=extra.pop("ok", True),
             caller_role=caller or "local_default",
             lifecycle_kind=kind, **extra)
    except Exception:
        pass


def _load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _index():
    return _load_json(os.path.join(root(), "index.json"), {})


def _save_index(idx):
    _save_json(os.path.join(root(), "index.json"), idx)


def _role(caller):
    return caller or "owner"  # 本地进程内直调等同 owner(同 permissions 口径)


def _deny(msg, kind="lifecycle_denied"):
    return {"ok": False, "error": msg, "error_kind": kind}


# ---------------- 提议包校验 ----------------

def validate_manifest(m):
    """返回问题清单,空=合格。"""
    p = []
    if not isinstance(m, dict):
        return ["manifest 须是对象"]
    op = m.get("op") or m.get("id")
    if not op or not OP_RE.match(str(op)):
        p.append("op 须大写字母开头、只含大写字母/数字/下划线、2-32 长")
    for f in ("domain", "reliable"):
        if not m.get(f):
            p.append(f"manifest 缺 {f}")
    iface = m.get("interface") or {}
    for f in ("input", "output", "state", "halt", "example_task"):
        if not iface.get(f):
            p.append(f"interface 缺 {f}")
    if iface.get("example_task", {}).get("op") != op:
        p.append("interface.example_task.op 须等于 op")
    if m.get("provenance") not in PROVENANCES:
        p.append(f"provenance 只认 {'/'.join(PROVENANCES)}")
    if m.get("side_effect") not in LEVELS:
        p.append(f"side_effect 只认 {'/'.join(LEVELS)}")
    if m.get("role") not in ROLES:
        p.append(f"role 只认 {'/'.join(ROLES)}")
    dose = m.get("domain_dose") or {}
    for f in ("in_domain", "edge", "out_of_domain"):
        if not dose.get(f):
            p.append(f"domain_dose 缺 {f}")
    ver = m.get("verifier") or {}
    cases = ver.get("cases") or []
    if len(cases) < 3:
        p.append("verifier.cases 至少 3 个域内用例")
    for c in cases:
        if not isinstance(c, dict) or "input" not in c or "expected" not in c:
            p.append("verifier.cases 每例须带 input 与 expected")
            break
    if not (ver.get("reject_cases") or []):
        p.append("verifier.reject_cases 至少 1 个域外拒绝用例")
    impl = m.get("impl") or {}
    kind = impl.get("kind")
    if kind not in IMPL_KINDS:
        p.append(f"impl.kind 只认 {'/'.join(IMPL_KINDS)},其它形态不支持")
    elif kind == "table":
        if not isinstance(impl.get("table"), dict) or not impl["table"]:
            p.append("impl.table 须是非空对象")
        if not impl.get("key_field"):
            p.append("impl.key_field 必填")
    elif kind == "expr":
        if not impl.get("expr"):
            p.append("impl.expr 必填")
    elif kind == "python":
        code = impl.get("code") or ""
        if not code or len(code.encode()) > MAX_CODE_BYTES:
            p.append(f"impl.code 必填且 <={MAX_CODE_BYTES} 字节")
        if "def run(" not in code:
            p.append("impl.code 须定义 run(task) 入口")
    return p


# ---------------- 实现执行(声明式 + 沙箱) ----------------

_EXPR_FUNCS = {"abs": abs, "min": min, "max": max, "round": round,
               "sqrt": math.sqrt}


def _run_expr(expr, task):
    tree = ast.parse(expr, mode="eval")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant):
            if not isinstance(node.value, (int, float)):
                raise ValueError("expr 只认数字常量")
            return node.value
        if isinstance(node, ast.Name):
            v = task.get(node.id)
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                raise ValueError(f"字段 {node.id} 须是数字")
            return v
        if isinstance(node, ast.BinOp) and isinstance(
                node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div,
                           ast.Mod, ast.Pow)):
            a, b = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(b) > 64:
                raise ValueError("指数过大拒绝")
            return {ast.Add: a + b, ast.Sub: a - b, ast.Mult: a * b,
                    ast.Div: a / b, ast.Mod: a % b,
                    ast.Pow: a ** b}[type(node.op)]
        if isinstance(node, ast.UnaryOp) and isinstance(
                node.op, (ast.USub, ast.UAdd)):
            v = ev(node.operand)
            return -v if isinstance(node.op, ast.USub) else v
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id in _EXPR_FUNCS and not node.keywords:
            return _EXPR_FUNCS[node.func.id](*[ev(a) for a in node.args])
        raise ValueError(f"expr 不支持的语法 {type(node).__name__}")

    return ev(tree)


def _run_table(impl, task):
    key = task.get(impl["key_field"])
    if key is None or isinstance(key, (dict, list)):
        raise ValueError(f"缺字段 {impl['key_field']}")
    table = impl["table"]
    if str(key) not in table:
        raise ValueError(f"查无此键 {key!r},弃权不猜")
    return table[str(key)]


_RUNNER = r'''
import json, sys, resource
resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
try:
    resource.setrlimit(resource.RLIMIT_AS, (256*1024*1024, 256*1024*1024))
except (ValueError, OSError):
    pass  # macOS 拒绝 RLIMIT_AS(真机 macOS 26.5 实测):回退模式无地址空间上限,其余 rlimit/audit 照旧
resource.setrlimit(resource.RLIMIT_FSIZE, (1024*1024, 1024*1024))
resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
ALLOWED = {"math", "re", "json", "statistics", "collections", "itertools"}
_real_import = __builtins__["__import__"] if isinstance(__builtins__, dict) else __builtins__.__import__
def guarded_import(name, *a, **k):
    if name.split(".")[0] not in ALLOWED:
        raise ImportError(f"import {name} 不在白名单")
    return _real_import(name, *a, **k)
payload = json.loads(sys.stdin.read())
import os as _os
def _audit(event, args):
    if event == "open":
        path, mode, flags = args[0], args[1], args[2]
        write = (mode and any(c in mode for c in "wax+")) or (flags & (_os.O_WRONLY | _os.O_RDWR | _os.O_CREAT | _os.O_TRUNC | _os.O_APPEND))
        if write and str(path) != "/dev/null":
            raise PermissionError("audit: open 写被拦")
    elif event.startswith(("socket.", "subprocess.", "os.system", "os.exec", "os.spawn", "os.fork", "ctypes.")):
        raise PermissionError(f"audit: {event} 被拦")
sys.addaudithook(_audit)
g = {"__builtins__": {"__import__": guarded_import, "abs": abs, "min": min,
     "max": max, "round": round, "len": len, "range": range, "sorted": sorted,
     "sum": sum, "str": str, "int": int, "float": float, "list": list,
     "dict": dict, "set": set, "tuple": tuple, "bool": bool,
     "enumerate": enumerate, "zip": zip, "ValueError": ValueError,
     "KeyError": KeyError, "TypeError": TypeError, "Exception": Exception,
     "isinstance": isinstance, "print": lambda *a, **k: None}}
try:
    exec(compile(payload["code"], "<core>", "exec"), g)
    out = g["run"](payload["task"])
    print(json.dumps({"ok": True, "result": out}, ensure_ascii=False))
except ValueError as e:
    print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
except Exception as e:
    print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}",
                      "crash": True}, ensure_ascii=False))
'''


def sandbox_backend():
    """Linux=bwrap;macOS=sandbox-exec 可用优先 seatbelt,rc71/
    sandbox_apply/负返回码(信号杀,如 SIGABRT rc=-6)自动回退
    restricted(受限子进程,隔离弱于 bwrap/Seatbelt)。"""
    if platform.system() == "Darwin":
        return "seatbelt" if shutil.which("sandbox-exec") else "restricted"
    if shutil.which("bwrap"):
        return "bwrap"
    return None


def _sbpl_str(path):
    return '"' + path.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _seatbelt_profile(tmpdir):
    """macOS Seatbelt(SBPL)profile:deny default、无网络、只读系统
    目录与当前 Python 解释器/标准库、只写临时目录、home 其余不可见。

    真机教训(2026-12-26):解释器在 Home 下时,旧 profile 只放行
    解释器文件本身、且 deny home 在其后,标准库被挡,runner
    SIGABRT rc=-6。故放行 sys.executable 真实路径、解释器目录、
    sys.prefix/base_prefix 与标准库目录只读,且这些 allow 排在
    deny home 之后(SBPL 后匹配优先)。"""
    exe = os.path.realpath(sys.executable)
    home = os.path.expanduser("~")
    py_paths = []
    for cand in (exe, sys.executable, os.path.dirname(exe),
                 sys.prefix, sys.base_prefix,
                 sysconfig.get_path("stdlib"),
                 sysconfig.get_path("platstdlib")):
        if not cand:
            continue
        cand = os.path.realpath(cand)
        if cand not in py_paths:
            py_paths.append(cand)
    py_read = " ".join(f"(subpath {_sbpl_str(c)})" for c in py_paths)
    return f"""(version 1)
(deny default)
(allow process-exec (literal {_sbpl_str(exe)})
       (literal {_sbpl_str(sys.executable)}))
(allow process-fork)
(allow sysctl-read)
(allow mach-lookup)
(allow file-read* (subpath "/usr") (subpath "/System")
       (subpath "/Library") (subpath "/private/etc")
       (subpath "/dev"))
(allow file-write* (subpath {_sbpl_str(tmpdir)}) (subpath "/private/tmp")
       (subpath "/tmp") (literal "/dev/null"))
(deny network*)
(deny file-read* (subpath {_sbpl_str(home)}))
(allow file-read* {py_read})
"""


def _exec_sandbox(cmd, code, task, env=None, cwd=None):
    try:
        return subprocess.run(
            cmd, input=json.dumps({"code": code, "task": task}),
            capture_output=True, text=True, timeout=CALL_TIMEOUT_S,
            env=env, cwd=cwd)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"沙箱执行超时 >{CALL_TIMEOUT_S}s,已杀")


def _run_python(code, task):
    backend = sandbox_backend()
    if backend is None:
        raise RuntimeError("本机无 bwrap 沙箱,python 形态不支持,拒绝执行")
    tmpdir = None
    if backend == "bwrap":
        cmd = ["bwrap", "--unshare-all", "--die-with-parent",
               "--ro-bind", "/usr", "/usr", "--ro-bind", "/lib", "/lib",
               "--ro-bind", "/lib64", "/lib64", "--ro-bind", "/bin", "/bin",
               "--tmpfs", "/tmp", "--dev", "/dev", "--chdir", "/tmp",
               "--clearenv", "--setenv", "PATH", "/usr/bin:/bin",
               sys.executable, "-I", "-c", _RUNNER]
        p = _exec_sandbox(cmd, code, task)
    else:
        tmpdir = tempfile.mkdtemp(prefix="coreshell-sandbox-")
        env = {"PATH": "/usr/bin:/bin", "HOME": tmpdir, "TMPDIR": tmpdir,
               "LANG": "en_US.UTF-8"}
        if backend == "seatbelt":
            cmd = ["sandbox-exec", "-p", _seatbelt_profile(tmpdir),
                   sys.executable, "-I", "-c", _RUNNER]
            p = _exec_sandbox(cmd, code, task, env=env, cwd=tmpdir)
            if (p.returncode == 71 or p.returncode < 0
                    or "sandbox_apply" in p.stderr):
                # 真 Mac 实测:系统层拒绝 rc71,或 profile 挡解释器/
                # 标准库致 SIGABRT rc=-6,回退受限子进程(隔离更弱)
                p = _exec_sandbox([sys.executable, "-I", "-c", _RUNNER],
                                  code, task, env=env, cwd=tmpdir)
        else:  # restricted
            p = _exec_sandbox([sys.executable, "-I", "-c", _RUNNER],
                              code, task, env=env, cwd=tmpdir)
    if tmpdir:
        shutil.rmtree(tmpdir, ignore_errors=True)
    if len(p.stdout.encode()) > MAX_OUTPUT_BYTES:
        raise RuntimeError("沙箱输出超上限,拒绝")
    lines = [ln for ln in p.stdout.strip().splitlines() if ln.strip()]
    if not lines:
        raise RuntimeError(f"沙箱无输出(rc={p.returncode}): "
                           f"{p.stderr.strip()[:200]}")
    r = json.loads(lines[-1])
    if not r.get("ok"):
        if r.get("crash"):
            raise RuntimeError("实现崩溃: " + r.get("error", ""))
        raise ValueError(r.get("error", "域外拒绝"))
    return r["result"]

def run_impl(impl, task):
    """执行实现,返回 result;域外抛 ValueError,崩溃/隔离抛 RuntimeError。"""
    kind = impl["kind"]
    if kind == "table":
        return _run_table(impl, task)
    if kind == "expr":
        return _run_expr(impl["expr"], task)
    return _run_python(impl["code"], task)


# ---------------- 四步接口 ----------------

def propose(manifest, caller=None):
    role = _role(caller)
    if role not in ("owner", "operator"):
        return _deny(f"caller={role} 不能 propose,提议权在 operator/owner")
    problems = validate_manifest(manifest)
    if problems:
        return _deny("提议包不合格: " + "; ".join(problems),
                     "lifecycle_bad_proposal")
    op = manifest.get("op") or manifest.get("id")
    manifest = dict(manifest, op=op, id=op)
    h = _hash(manifest)
    pid = f"{op.lower()}-{h[:12]}"
    rec = {"proposal_id": pid, "op": op, "manifest": manifest,
           "hash": h, "proposer": role, "status": "proposed",
           "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    _save_json(os.path.join(root(), "proposals", pid + ".json"), rec)
    _emit("propose", op, role, proposal_id=pid, hash=h)
    return {"ok": True, "proposal_id": pid, "op": op, "hash": h,
            "status": "proposed",
            "next": "verify 过后才能 register"}


def _load_proposal(pid):
    rec = _load_json(os.path.join(root(), "proposals", pid + ".json"), None)
    return rec


def verify(proposal_id, caller=None):
    role = _role(caller)
    if role not in ("owner", "operator"):
        return _deny(f"caller={role} 不能 verify")
    rec = _load_proposal(proposal_id)
    if rec is None:
        return _deny(f"提议 {proposal_id} 不存在", "lifecycle_not_found")
    m, op = rec["manifest"], rec["op"]
    checks = []

    def chk(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    problems = validate_manifest(m)
    chk("manifest_fields", not problems, "; ".join(problems))
    # 撞名:已登记的静态核不许覆盖;生命周期核改版走新版本
    reg = _load_json(registry_path(), {"cores": []})
    static_ids = {c["id"] for c in reg.get("cores", [])
                  if not c.get("lifecycle")}
    chk("no_name_collision", op not in static_ids,
        f"{op} 与已登记静态核撞名" if op in static_ids else "")
    impl = m["impl"]
    if impl["kind"] == "python":
        chk("sandbox_available", sandbox_backend() is not None,
            "无沙箱后端,python 形态不支持"
            if sandbox_backend() is None else sandbox_backend())
        banned = [t for t in ("socket", "subprocess", "os.", "sys.",
                              "open(", "__import__", "eval(", "exec(")
                  if t in impl["code"]]
        chk("no_banned_tokens", not banned,
            f"代码含禁用标识 {banned}" if banned else "")
    ver = m["verifier"]
    t0 = time.time()
    for i, case in enumerate(ver["cases"]):
        try:
            got = run_impl(impl, dict(case["input"]))
            chk(f"case[{i}]", got == case["expected"],
                "" if got == case["expected"]
                else f"得 {got!r} 期望 {case['expected']!r}")
        except Exception as e:
            chk(f"case[{i}]", False, f"{type(e).__name__}: {e}")
    for i, bad in enumerate(ver.get("reject_cases") or []):
        try:
            got = run_impl(impl, dict(bad))
            chk(f"reject[{i}]", False, f"域外输入没拒绝,得 {got!r}")
        except ValueError:
            chk(f"reject[{i}]", True)
        except Exception as e:
            chk(f"reject[{i}]", False,
                f"崩溃而非明说拒绝: {type(e).__name__}: {e}")
    # 盐测:域内用例字段类型翻转(数字->字符串/字符串->数字/加未知字段
    # 结构)应拒绝或结果变化,不许原样吐期望值蒙混
    for i, case in enumerate(ver["cases"][:3]):
        salted = {}
        for k, v in case["input"].items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                salted[k] = str(v) + "x"
            elif isinstance(v, str):
                salted[k] = v + "\x00salt"
            else:
                salted[k] = v
        try:
            got = run_impl(impl, salted)
            chk(f"salt[{i}]", got != case["expected"],
                "盐测输入仍吐期望值,疑似写死答案" if got == case["expected"]
                else "")
        except ValueError:
            chk(f"salt[{i}]", True)
        except Exception as e:
            chk(f"salt[{i}]", False, f"盐测崩溃: {type(e).__name__}: {e}")
    elapsed = time.time() - t0
    chk("performance", elapsed < 10.0, f"验算耗时 {elapsed:.2f}s")
    passed = all(c["ok"] for c in checks)
    report = {"proposal_id": proposal_id, "op": op, "hash": rec["hash"],
              "passed": passed, "checks": checks,
              "elapsed_s": round(elapsed, 3),
              "role": m["role"],
              "guarantee": ("域内 exact(用例+验算门)" if m["role"] == "exact"
                            else "近似核,只报用例通过率,不承诺满分"),
              "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    rec["status"] = "verified" if passed else "verify_failed"
    rec["verify_report"] = report
    _save_json(os.path.join(root(), "proposals", proposal_id + ".json"), rec)
    _emit("verify", op, role, proposal_id=proposal_id, hash=rec["hash"],
          ok=passed)
    return {"ok": passed, "proposal_id": proposal_id, "op": op,
            "passed": passed, "checks": checks,
            "error": None if passed else
            "verify 未过: " + "; ".join(
                f"{c['check']}({c['detail']})" for c in checks if not c["ok"])}


def _registry_entry(m, version, enabled):
    return {
        "id": m["op"], "type": "lifecycle_" + m["provenance"],
        "tier": m.get("tier", "生命周期登记核"),
        "config": f"cores/lifecycle_store/versions/{m['op']}/v{version}.json",
        "weights": None, "seeds": [], "domain": m["domain"],
        "reliable": m["reliable"], "interface": m["interface"],
        "verifier": "cores/lifecycle.py verify 门(用例/拒绝/盐测/沙箱)",
        "credit": "生命周期登记核/非基因组", "default_route": True,
        "genome_counterpart": None, "version": version,
        "enabled": enabled, "dependencies": ["cores/lifecycle.py"],
        "provenance": m["provenance"], "role": m["role"],
        "side_effect": m["side_effect"], "domain_dose": m["domain_dose"],
        "lifecycle": True,
    }


def _sync_registry(op, manifest, version, enabled):
    reg = _load_json(registry_path(), {"cores": []})
    cores = [c for c in reg.get("cores", []) if c["id"] != op]
    cores.append(_registry_entry(manifest, version, enabled))
    reg["cores"] = cores
    reg["core_count"] = len(cores)
    by = {}
    for c in cores:
        by[c.get("type", "?")] = by.get(c.get("type", "?"), 0) + 1
    reg["by_type"] = by
    _save_json(registry_path(), reg)
    # schema 四格式重生成
    try:
        import schema_export
        tools = schema_export.build(registry_file=registry_path())
        outdir = schemas_dir()
        os.makedirs(outdir, exist_ok=True)
        for name, fn in schema_export.FORMATS.items():
            _save_json(os.path.join(outdir, name + ".json"), fn(tools))
    except Exception as e:
        return f"schema 重生成失败: {e}"
    return None


def register(proposal_id, caller=None, grants=None, approve=False):
    role = _role(caller)
    if role not in ("owner", "operator"):
        return _deny(f"caller={role} 不能 register")
    rec = _load_proposal(proposal_id)
    if rec is None:
        return _deny(f"提议 {proposal_id} 不存在", "lifecycle_not_found")
    if rec.get("status") != "verified" or \
            not (rec.get("verify_report") or {}).get("passed"):
        return _deny("verify 未全过,不登记(登记权在验算门)",
                     "lifecycle_unverified")
    if rec["hash"] != _hash(rec["manifest"]):
        return _deny("提议包哈希对不上,验后被改过,拒绝登记",
                     "lifecycle_hash_mismatch")
    m, op = rec["manifest"], rec["op"]
    level = m["side_effect"]
    if level in ("irreversible_write", "physical"):
        if not (role == "owner" and approve and level in (grants or ())):
            return _deny(f"副作用 {level} 必须 owner 显式批准"
                         f"(approve+grants 点名),不自动登记",
                         "lifecycle_needs_owner")
    elif level == "reversible_write":
        if not (role == "owner" or level in (grants or ())):
            return _deny("副作用 reversible_write 须 owner 批准或 "
                         "grants 点名", "lifecycle_needs_owner")
    idx = _index()
    cur = idx.get(op, {"versions": [], "current": None, "enabled": False})
    version = (max(cur["versions"]) + 1) if cur["versions"] else 1
    _save_json(os.path.join(root(), "versions", op, f"v{version}.json"),
               {"op": op, "version": version, "manifest": m,
                "hash": rec["hash"], "registered_by": role,
                "verify_report": rec["verify_report"],
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
    cur["versions"] = sorted(set(cur["versions"] + [version]))
    cur["current"] = version
    cur["enabled"] = True
    idx[op] = cur
    _save_index(idx)
    warn = _sync_registry(op, m, version, True)
    rec["status"] = "registered"
    rec["registered_version"] = version
    _save_json(os.path.join(root(), "proposals", proposal_id + ".json"), rec)
    _emit("register", op, role, proposal_id=proposal_id, hash=rec["hash"],
          core_version=version)
    return {"ok": True, "op": op, "version": version, "enabled": True,
            "side_effect": level, "warning": warn}


def deprecate(op, caller=None):
    role = _role(caller)
    if role != "owner":
        return _deny(f"caller={role} 不能 deprecate,停用权在 owner")
    idx = _index()
    cur = idx.get(op)
    if not cur:
        return _deny(f"{op} 不是生命周期登记核", "lifecycle_not_found")
    cur["enabled"] = False
    cur["safety_epoch"] = int(cur.get("safety_epoch", 0)) + 1
    idx[op] = cur
    _save_index(idx)
    ver = _load_json(os.path.join(
        root(), "versions", op, f"v{cur['current']}.json"), {})
    warn = _sync_registry(op, ver["manifest"], cur["current"], False) \
        if ver else None
    _emit("deprecate", op, role, core_version=cur["current"],
          safety_epoch=cur["safety_epoch"])
    return {"ok": True, "op": op, "version": cur["current"],
            "enabled": False, "warning": warn,
            "safety_epoch": cur["safety_epoch"],
            "note": "停用不抹除:旧版与历史事件保留,schema 不再导出"}


def rollback(op, version, caller=None):
    role = _role(caller)
    if role != "owner":
        return _deny(f"caller={role} 不能 rollback,回滚权在 owner")
    idx = _index()
    cur = idx.get(op)
    if not cur or version not in cur["versions"]:
        return _deny(f"{op} 无版本 v{version} 可回滚",
                     "lifecycle_not_found")
    ver = _load_json(os.path.join(
        root(), "versions", op, f"v{version}.json"), None)
    if ver is None:
        return _deny(f"{op} v{version} 版本文件缺失", "lifecycle_not_found")
    cur["current"] = version
    cur["enabled"] = True
    cur["safety_epoch"] = int(cur.get("safety_epoch", 0)) + 1
    idx[op] = cur
    _save_index(idx)
    warn = _sync_registry(op, ver["manifest"], version, True)
    _emit("rollback", op, role, core_version=version, hash=ver.get("hash"),
          safety_epoch=cur["safety_epoch"])
    return {"ok": True, "op": op, "version": version, "enabled": True,
            "warning": warn, "safety_epoch": cur["safety_epoch"]}


def list_versions(op=None):
    idx = _index()
    if op:
        return {"ok": True, "op": op, **(idx.get(op) or
                {"versions": [], "current": None, "enabled": False})}
    return {"ok": True, "cores": idx}


def current(op):
    """返回 (manifest, version, enabled) 或 None(非生命周期核)。"""
    cur = _index().get(op)
    if not cur or cur.get("current") is None:
        return None
    ver = _load_json(os.path.join(
        root(), "versions", op, f"v{cur['current']}.json"), None)
    if ver is None:
        return None
    return ver["manifest"], cur["current"], bool(cur.get("enabled"))


def snapshot_op(op):
    """任务级快照条目:生命周期核返回版本/enabled/safety_epoch,
    非生命周期核返回 None(静态核快照由中枢读 registry)。"""
    cur = _index().get(op)
    if not cur or cur.get("current") is None:
        return None
    return {"version": cur["current"],
            "enabled": bool(cur.get("enabled")),
            "lifecycle": True,
            "safety_epoch": int(cur.get("safety_epoch", 0))}


def _version_manifest(op, version):
    ver = _load_json(os.path.join(
        root(), "versions", op, f"v{version}.json"), None)
    return ver["manifest"] if ver else None


def effective(op, pin=None):
    """解析本次调用实际生效的 (manifest, version, enabled,
    safety_override)。pin 是任务快照条目 {version, safety_epoch}:
    epoch 未变钉住快照版(register 新版不影响);epoch 变了说明
    deprecate/rollback 安全动作发生,按当前状态走。无 pin 解析当前版。
    非生命周期核返回 None。"""
    cur = _index().get(op)
    if not cur or cur.get("current") is None:
        return None
    enabled = bool(cur.get("enabled"))
    epoch = int(cur.get("safety_epoch", 0))
    if pin and int(pin.get("safety_epoch", 0)) == epoch:
        m = _version_manifest(op, pin["version"])
        if m is None:
            return None, pin["version"], enabled, False
        return m, pin["version"], enabled, False
    m = _version_manifest(op, cur["current"])
    if m is None:
        return None
    return m, cur["current"], enabled, bool(pin)


def call_core(op, task, pin=None):
    """中枢分发:生命周期核调用。非生命周期核返回 None 交回中枢。
    pin 给了就钉住任务快照版,安全动作(deprecate/rollback)例外
    立即生效,见模块头钉版语义。"""
    got = effective(op, pin)
    if got is None:
        return None
    m, version, enabled, safety_override = got
    pin_fields = {}
    if pin:
        pin_fields = {"pinned": not safety_override,
                      "pinned_version": pin["version"],
                      "safety_override": safety_override}
    if m is None:
        return {"ok": False, "op": op, "core_version": version,
                "error": f"{op} 钉住版本 v{version} 文件缺失,拒绝",
                "error_kind": "lifecycle_not_found", **pin_fields}
    if not enabled:
        return {"ok": False, "op": op, "core_version": version,
                "error": f"{op} v{version} 已停用(deprecated),"
                         f"调用拒绝;历史版本保留可回滚"
                         + (";钉版不绕过停用" if pin else ""),
                "error_kind": "core_deprecated", **pin_fields}
    inner = {k: v for k, v in task.items()
             if k not in ("op", "caller", "grants", "profile", "core")}
    try:
        result = run_impl(m["impl"], inner)
    except ValueError as e:
        return {"ok": False, "op": op, "core_version": version,
                "error": f"域外拒绝: {e}", "error_kind": "domain_reject",
                **pin_fields}
    except RuntimeError as e:
        return {"ok": False, "op": op, "core_version": version,
                "error": str(e), "error_kind": "core_crash", **pin_fields}
    # 验算门:结果须 JSON 可序列化且大小受限;exact 核用例口径已在
    # verify 证明,调用期再查结果形态不漂移
    try:
        blob = json.dumps(result, ensure_ascii=False)
    except (TypeError, ValueError):
        return {"ok": False, "op": op, "core_version": version,
                "error": "结果不可序列化,验算门拦下",
                "error_kind": "verify_gate", **pin_fields}
    if len(blob.encode()) > MAX_OUTPUT_BYTES:
        return {"ok": False, "op": op, "core_version": version,
                "error": "结果超上限,验算门拦下", "error_kind": "verify_gate",
                **pin_fields}
    return {"ok": True, "op": op, "result": result,
            "source": "lifecycle_core", "credit": "生命周期登记核/非基因组",
            "core_id": op, "core_version": version,
            "provenance": m["provenance"],
            "verified": True if m["role"] == "exact" else None,
            "trust": "ok" if m["role"] == "exact" else "approximate",
            "side_effect": m["side_effect"], **pin_fields}
