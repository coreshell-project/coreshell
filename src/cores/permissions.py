#!/usr/bin/env python3
"""核壳权限边界(壳六件第六件,2026-12-26 落地)。

按 PROTOCOL 11.4 副作用四级登记与授权:
  none < read < reversible_write < irreversible_write < physical
现行 51 核只有 QUOTE 读 source_file 算 read,其余全是 none;
写/物理级别先把门立好,执行核入库时登记 side_effect 即受管,
不许先接线后补权限。

调用方身份:task 带 caller=<角色>。角色是宿主适配层认证后传入的
声明,中枢本身不做认证——进程内直调即信任边界,所以不带 caller
等同本地 owner(向后兼容,事件流标 local_default 不冒充已认证)。
带了 caller 就按角色天花板管,未知角色拒绝不猜。

  owner    none/read/reversible_write;irreversible_write 与
           physical 还须 grants 显式点名该级别
  operator none/read/reversible_write
  viewer   none(QUOTE 内联原文可,source_file 读文件拒)
  external none

grants:task 可带 grants=[级别...] 作能力收窄清单——给了就必须
命中清单才放行;grants 只能收窄不能放大,viewer 带 grants=[read]
照样拒。未知级别拒绝。授权范围超了明说,不静默降级执行。
"""

LEVELS = ("none", "read", "reversible_write",
          "irreversible_write", "physical")

# 角色天花板:该角色默认可达的最高级别(含以下全部)
ROLE_CEILING = {
    "owner": "physical",
    "operator": "reversible_write",
    "viewer": "none",
    "external": "none",
}

# 即便 owner 也须 grants 显式点名的级别(协议 11.4)
EXPLICIT_GRANT_LEVELS = ("irreversible_write", "physical")

ROLES = {
    "owner": "全部;不可逆写/物理动作须 grants 显式点名",
    "operator": "无副作用/只读/可逆写",
    "viewer": "只许无副作用(读文件拒)",
    "external": "只许无副作用",
    "(不带)": "本地进程内直调,等同 owner,事件标 local_default",
}


def side_effect_of(op, task):
    """本次调用的副作用级别。静态登记在 registry side_effect 字段
    (该核最高级别),这里按实际参数定级:QUOTE 带 source_file 才
    是 read,内联原文是 none,不多收权限。"""
    if op == "QUOTE" and task.get("source_file"):
        return "read"
    return "none"


def check(caller, grants, level):
    """返回 (allowed, reason, caller_role)。caller=None 是本地直调。"""
    if level not in LEVELS:
        return False, f"未知副作用级别 {level!r},拒绝", caller
    if grants is not None:
        if not isinstance(grants, (list, tuple)):
            return False, "grants 须是级别清单,拒绝", caller
        bad = [g for g in grants if g not in LEVELS]
        if bad:
            return False, (f"grants 含未知级别 {bad},只认 "
                           + "/".join(LEVELS) + ";拒绝"), caller
    if caller is None:
        role = "local_default"
        ceiling = "physical"
    elif caller in ROLE_CEILING:
        role = caller
        ceiling = ROLE_CEILING[caller]
    else:
        return False, (f"未知 caller 角色 {caller!r},只认 "
                       + "/".join(ROLE_CEILING) + ";拒绝不猜"), caller
    if LEVELS.index(level) > LEVELS.index(ceiling):
        return False, (f"caller={role} 天花板 {ceiling},"
                       f"本次副作用 {level} 超权限拒绝"), role
    if level in EXPLICIT_GRANT_LEVELS and level not in (grants or ()):
        return False, (f"副作用 {level} 须 grants 显式点名授权,"
                       f"未授权拒绝"), role
    if grants is not None and level not in grants:
        return False, (f"grants={list(grants)} 未含本次副作用 "
                       f"{level},超授权范围拒绝"), role
    return True, "", role
