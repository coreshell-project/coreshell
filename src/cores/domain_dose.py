#!/usr/bin/env python3
"""核适用域剂量标注(SIM 借鉴④,2026-12-26 02:15 定版,03:14 队列落地)。

对应 SIM 的 partial 带剂量条件:一个核不是只有"能/不能",输入落在
域内(in_domain)/边缘(edge)/域外(out_of_domain)三档,结论强度随档变。
- 域内:输入在 domain 内且在 reliable 的强子范围内(或代码/查表 exact)。
- 边缘:输入仍在 domain 内,但超出 reliable 强子范围(基因组长尾、
  弱可靠档),或走规则生成兜底(词表外),或 ASK 只给工具层路由。
  边缘结果必须带验算门/trust 标注读,不许当域内 exact 用。
- 域外:超出 domain,中枢拒绝不猜;ASK 开放问题同档。
zone 判的是输入位置,不是本次对错:域内也可能验算未过(那是
trust_belief 管的后验),边缘也可能答对。两者分开记,不互相冒充。
profile/权限/未知 op/未接线拒绝与适用域无关,标 not_applicable,
不硬塞进域外充数。

registry.json 每核带 domain_dose{in_domain,edge,out_of_domain} 三段
文字(由本文件 --fill 按 domain/reliable/type 生成,改口径改这里再重填);
中枢每次调用结果附 domain_zone{zone,basis},事件流同步带 zone。
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REGISTRY = os.path.join(HERE, "registry.json")

# 基因组核的强子范围:op -> (判定函数名, 边缘说明)。
# 不在此表且 type=genome 的核:整个 domain 都是边缘(可靠未达强/exact)。
GENOME_STRONG = {
    "COPY":   (None, "无边缘带:全长网格实测100/100"),
    "VERIFY": (None, "无边缘带:新种子tol05=1.00"),
    "SORT":   ("len<=5", "长度6-7:长7实测21/33,靠验算门兜底"),
    "LOOKUP": ("pairs<=2", "3-6对:六对实测6/15,靠验算门兜底"),
    "ZH_MEASURE": ("context<=7", "上下文>7:盐测len9 exact93.2%,shape扰动崩"),
    "SYM_COPY": ("text<=5", "符号数6-7:训练len3-5、val_long len7外推"),
    "SYM_CASE": ("text<=5", "串长6-7:训练len3-5外推;混合大小写直接域外拒绝"),
    "SYM_TONE_STRIP": ("text<=5", "串长6-7:训练len3-5外推"),
    "SYM_NEXT": ("text<=5", "串长6-7:len7逐位0.8586、整串78/100"),
}
# 规则生成兜底的查表核:词表内域内,词表外边缘。
RULE_FALLBACK = {"EN_PAST_WORD", "EN_FORM"}


def dose_for(core):
    """由 registry 一核的 domain/reliable/type 生成三档剂量文字。"""
    cid, typ = core["id"], core["type"]
    base = cid[:-5] if cid.endswith("_CODE") else cid
    if typ == "router":  # ASK
        return {
            "in_domain": "确定性类问题,中枢分类后由对应核直答并标注来源",
            "edge": "实时/外部数据类:只给工具层路由判定,不在核内作答",
            "out_of_domain": "开放问题:不在域内,拒绝不代答",
        }
    if typ == "genome":
        if base in GENOME_STRONG:
            strong, edge = GENOME_STRONG[base]
            in_txt = core["domain"] + (f";强子范围 {strong}" if strong
                                       else ";全域强")
            return {"in_domain": in_txt, "edge": edge,
                    "out_of_domain": f"超出「{core['domain']}」:拒绝不猜"}
        return {
            "in_domain": core["domain"] + "(无强子范围:全域按边缘读)",
            "edge": f"全域边缘:reliable={core['reliable']};"
                    "结果须过验算门、带 trust 标注,不当 exact 用",
            "out_of_domain": f"超出「{core['domain']}」:拒绝不猜",
        }
    if typ == "distilled":
        return {
            "in_domain": core["domain"] + ";近似核:域内与教师一致率0.9905"
                         "(留出4000点),给标签时仍不当 exact 用,verified=None",
            "edge": "低置信弃权带 |p-0.5|<0.1:返回 label=None 不猜,"
                    "调度层不许拿概率硬定标签",
            "out_of_domain": f"超出「{core['domain']}」:抛错明说,不猜"
                             "(分布外一致率0.9663 只作实测报数,不放行)",
        }
    if typ == "perception":
        return {
            "in_domain": core["domain"] + ";感知近似:干净印刷体样图字符准确率1.0,verified=None",
            "edge": "低置信行丢弃计数;拍照/手写/遮挡准确率下降,靠置信度门控",
            "out_of_domain": "无文本/全部低置信/引擎未装:拒绝不猜字",
        }
    if typ == "compiled":
        return {
            "in_domain": core["domain"] + ";编译核手写权重域内 exact(一步转移穷举+长程不漂移已验)",
            "edge": "无边缘带:任意长同口径,域外直接拒绝,不降级猜测",
            "out_of_domain": f"超出「{core['domain']}」:抛错明说,不猜",
        }
    # code_lookup
    if base in RULE_FALLBACK:
        return {
            "in_domain": core["domain"] + ";登记词表内 exact",
            "edge": "词表外按拼写规则生成,trust=low,未收录不规则形会错",
            "out_of_domain": "非英文动词原形/非法 form:拒绝",
        }
    return {
        "in_domain": core["domain"] + ";确定性 exact",
        "edge": "无边缘带:域内 exact,域外直接拒绝,不降级猜测",
        "out_of_domain": f"超出「{core['domain']}」:抛错明说,不猜",
    }


def _len_of(task, *keys):
    for k in keys:
        v = task.get(k)
        if isinstance(v, (list, tuple, str)):
            return len(v)
    return None


def _genome_zone(op, task):
    """基因组路的域位:强子范围外=边缘。返回 (zone, basis)。"""
    if op not in GENOME_STRONG:
        return "edge", f"{op} 基因组全域边缘(reliable 未达强/exact,验算门兜底)"
    strong, edge = GENOME_STRONG[op]
    if strong is None:
        return "in_domain", f"{op} 全域强子范围"
    n = {"len<=5": _len_of(task, "values"),
         "pairs<=2": _len_of(task, "pairs"),
         "context<=7": _len_of(task, "context"),
         "text<=5": _len_of(task, "text")}[strong]
    limit = int(strong.split("<=")[1])
    if n is None:  # 缺字段时核本身会拒;走到这里说明已 ok,按域内记并注明
        return "in_domain", f"{op} 强子范围 {strong}(长度字段缺省)"
    if n <= limit:
        return "in_domain", f"{op} 输入规模 {n} 在强子范围 {strong} 内"
    return "edge", f"{op} 输入规模 {n} 超强子范围 {strong}:{edge}"


def classify(op, task, result, route):
    """给一次中枢调用标域位。result 是中枢结果 dict,route 是路由标注。"""
    err = str(result.get("error", ""))
    if not result.get("ok"):
        if (err.startswith("profile=") or "未知 profile" in err
                or "未知 caller" in err or "超权限" in err
                or "超授权范围" in err or "grants" in err
                or "注册表没有" in err or "未接线" in err
                or "core 只认" in err or "无代码核" in err
                or "无基因组对照" in err or "只有编译核" in err
                or "无编译核" in err or "只有蒸馏核" in err
                or "无蒸馏核" in err):
            return {"zone": "not_applicable",
                    "basis": "profile/权限/注册表拒绝,与适用域无关"}
        return {"zone": "out_of_domain",
                "basis": f"超出 {op} 适用域被拒:{err[:80]}"}
    if op == "ASK":
        r = result.get("route")
        if r == "工具层":
            return {"zone": "edge", "basis": "ASK 实时类只给工具层路由,不在核内作答"}
        if r == "不在域内":
            return {"zone": "out_of_domain", "basis": "ASK 开放问题不在域内,不代答"}
        return {"zone": "in_domain", "basis": "ASK 确定性类由对应核直答"}
    if route == "distilled":
        if result.get("abstained"):
            return {"zone": "edge",
                    "basis": f"{op} 蒸馏核低置信弃权带,label=None 不猜"}
        return {"zone": "in_domain",
                "basis": f"{op} 蒸馏核域内近似(一致率0.9905,非 exact,"
                         "verified=None)"}
    if route == "perception":
        return {"zone": "in_domain",
                "basis": f"{op} 感知核域内近似(置信度门控,非 exact,"
                         "verified=None)"}
    if route == "genome":
        zone, basis = _genome_zone(op, task)
        return {"zone": zone, "basis": basis}
    # code / lookup 保证层:exact=域内,规则生成兜底=边缘
    if result.get("trust") == "low" or result.get("verified") == "rule":
        return {"zone": "edge",
                "basis": f"{op} 走规则生成兜底(trust=low),非词表/exact 保证"}
    return {"zone": "in_domain", "basis": f"{op} {route} 路确定性 exact"}


def fill(path=REGISTRY):
    d = json.load(open(path, encoding="utf-8"))
    for c in d["cores"]:
        c["domain_dose"] = dose_for(c)
    d["domain_dose_filled"] = True
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    return len(d["cores"])


def check_registry(path=REGISTRY):
    d = json.load(open(path, encoding="utf-8"))
    bad = []
    for c in d["cores"]:
        dose = c.get("domain_dose") or {}
        vals = [dose.get(k, "") for k in
                ("in_domain", "edge", "out_of_domain")]
        if not all(isinstance(v, str) and len(v) >= 4 for v in vals):
            bad.append((c["id"], "三档缺失或过短"))
        elif len(set(vals)) != 3:
            bad.append((c["id"], "三档文字重复"))
    return bad


if __name__ == "__main__":
    if "--fill" in sys.argv:
        print(f"domain_dose 已写入 {fill()} 核")
    bad = check_registry()
    print(f"registry 剂量校验:{'全过' if not bad else bad}")
    sys.exit(1 if bad else 0)
