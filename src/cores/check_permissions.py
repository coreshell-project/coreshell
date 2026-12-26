#!/usr/bin/env python3
"""权限边界自测:真调用中枢验角色天花板/grants 收窄/向后兼容,
再直测 permissions.check 的写/物理级别(现行核无写操作,门先立)。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
from ab_hub import call
import permissions

QUOTE_FILE = {"op": "QUOTE", "source_file": "ROADMAP.md",
              "anchor": "核壳", "occurrence": 0}
CASES = [
    ({"op": "COPY", "values": [0.2, 0.9, 0.4]}, True,
     "不带 caller 本地直调向后兼容"),
    (dict(QUOTE_FILE), True, "不带 caller 读文件放行(本地信任)"),
    (dict(QUOTE_FILE, caller="owner"), True, "owner 读文件放行"),
    (dict(QUOTE_FILE, caller="operator"), True, "operator 读文件放行"),
    (dict(QUOTE_FILE, caller="viewer"), False, "viewer 读文件拒"),
    (dict(QUOTE_FILE, caller="external"), False, "external 读文件拒"),
    ({"op": "QUOTE", "source": "abc核壳xyz", "anchor": "核壳",
      "caller": "viewer"}, True, "viewer 内联 QUOTE 无副作用放行"),
    (dict(QUOTE_FILE, caller="viewer", grants=["read"]), False,
     "grants 不能放大 viewer 天花板"),
    (dict(QUOTE_FILE, caller="owner", grants=["none"]), False,
     "grants 收窄:清单未含 read 拒"),
    (dict(QUOTE_FILE, caller="owner", grants=["read"]), True,
     "grants 含 read 放行"),
    ({"op": "COPY", "values": [0.2, 0.9], "caller": "root"}, False,
     "未知 caller 角色拒绝不猜"),
    ({"op": "COPY", "values": [0.2, 0.9], "caller": "owner",
      "grants": ["sudo"]}, False, "未知 grants 级别拒绝"),
]

# 写/物理级别直测(无现行核触发,验门本身)
LEVEL_CASES = [
    (("owner", None, "reversible_write"), True, "owner 可逆写默认放"),
    (("operator", None, "reversible_write"), True, "operator 可逆写放"),
    (("viewer", None, "reversible_write"), False, "viewer 可逆写拒"),
    (("owner", None, "irreversible_write"), False,
     "owner 不可逆写无 grants 拒"),
    (("owner", ["irreversible_write"], "irreversible_write"), True,
     "owner 不可逆写 grants 点名放"),
    (("operator", ["irreversible_write"], "irreversible_write"), False,
     "operator 不可逆写 grants 也放大不了"),
    (("owner", None, "physical"), False, "owner 物理动作无 grants 拒"),
    (("owner", ["physical"], "physical"), True,
     "owner 物理动作 grants 点名放"),
    ((None, ["none"], "read"), False, "本地直调带 grants 也受收窄"),
]

def main():
    bad = 0
    for task, want, desc in CASES:
        r = call(dict(task))
        got = bool(r.get("ok"))
        if got != want:
            bad += 1
        print(f"{'ok ' if got == want else 'FAIL'} {desc}: ok={got} "
              f"want={want} role={r.get('caller_role')} "
              f"level={r.get('side_effect')} err={r.get('error','')[:50]}")
    for args, want, desc in LEVEL_CASES:
        got, why, _ = permissions.check(*args)
        if got != want:
            bad += 1
        print(f"{'ok ' if got == want else 'FAIL'} {desc}: "
              f"allowed={got} want={want} {why[:50]}")
    total = len(CASES) + len(LEVEL_CASES)
    print(f"{total - bad}/{total} 过")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
