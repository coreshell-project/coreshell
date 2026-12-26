"""把 registry.json 51 核的占位 interface 补成具体字段+可跑 example_task。
接口口径以 ab_hub.call 分发与各 handler 的 task 字段为准;example 由
cores/check_registry.py 逐个真调用验证(ok 才算接口成立)。"""
import json, os
HERE = os.path.dirname(os.path.abspath(__file__))
# op -> (input, output, example_task_without_op)
SPEC = {
 "COPY": ("values: float[](0.1网格,长3-7,不重复)", "result/snapped: 同序值列表", {"values":[0.2,0.9,0.4]}),
 "SORT": ("values: float[](0.1网格,长3-7,不重复)", "result/snapped: 升序值列表", {"values":[0.2,0.9,0.4]}),
 "LOOKUP": ("pairs: [[key,value]...](2-6对,0.1网格), query: float(须在键中)", "result/snapped: query 对应 value", {"pairs":[[0.1,0.8],[0.5,0.6]],"query":0.5}),
 "MATH_SUM": ("values: float[](0.1网格,长3-7)", "result: 真实和; scaled: sum/7(基因组缩放口径)", {"values":[0.3,0.4,0.2]}),
 "MATH_MEDIAN": ("values: float[](0.1网格,长3-7)", "result/snapped: 中位数", {"values":[0.3,0.9,0.2]}),
 "MATH_PARITY": ("bits: int[](0/1,长3-7)", "result/snapped: 奇偶 0/1", {"bits":[1,0,1,1]}),
 "OCCLUDE": ("positions: float[](可见位置[0,1],长3-7), occluded: int=4(1-4), predict: int=5(1-5)", "result/positions: 遮挡+预测段位置列表", {"positions":[0.1,0.2,0.3],"occluded":2,"predict":2}),
 "INTERVENE": ("x0: float[-0.5,0.5], actions: float[](长3-9,每步[-1,1])", "result/y: 终值[0,1]口径; xf: 2y-1", {"x0":0.0,"actions":[0.5,-0.5,0.5]}),
 "PLAN": ("start/target: float[0.1,0.9], winds: float[](逐步风扰,长3-9)", "result/actions: 逐步动作列表,终点对齐 target", {"start":0.2,"target":0.7,"winds":[0.0,0.0,0.0]}),
 "TOOLCALL": ("pairs: [[key,value]...], query: float, delta: float", "result/estimate: 查表值+delta", {"pairs":[[0.1,0.8],[0.5,0.6]],"query":0.5,"delta":0.1}),
 "VERIFY": ("values: float[], claim: float(声称的均值)", "result/estimate: 0.5+(claim-mean)/2; claim_consistent: |result-0.5|<0.05", {"values":[0.2,0.4,0.6],"claim":0.4}),
 "ZH_MEASURE": ("noun: str(9登记名词之一) 或 noun_class: int 0-8", "result/classifier: 量词; code: 量词码", {"noun":"纸"}),
 "EN_PAST": ("verbs: int[](动词码0-8不重复,长3-7), query: int(须在verbs中);真实单词走EN_PAST_WORD", "code: 过去式型码0/1/2(三选一,弱)", {"verbs":[0,1,2],"query":1}),
 "ASM_EXEC": ("program: [[op,k]...](首条MOV,后ADD/SUB,共3-8条,k 0-9整数)", "R/result: 终值; reachable: 可达区间", {"program":[["MOV",3],["ADD",2],["SUB",1]]}),
 "RS_MATCH": ("pats: int[](-1通配或0-5), outs: float[](0.05-0.95,与pats等长2-6), scrut: int 0-5(须有命中臂)", "value/result: 首命中臂输出; arm: 臂序号", {"pats":[0,-1],"outs":[0.2,0.8],"scrut":0}),
 "BLOCK_JUDGE": ("genre: WIKI|BOOK|PAPER, blocks: float[][](1-48块x8维特征,约[0,1.2])", "snapped: 每块0杂/0.8标题/1正文; estimate/seeds_agree", {"genre":"WIKI","blocks":[[0.5]*8,[0.1]*8]}),
 "SYM_ENCODE": ("text: str(233符号清单内)", "ids: 符号ID列表", {"text":"A"}),
 "SYM_DECODE": ("ids: int[](233符号清单内ID)", "text: 还原文本", {"ids":[0]}),
 "SYM_COPY": ("text: str(清单内,任意长可重复)", "result/text: 原文逐字", {"text":"aB1"}),
 "SYM_CASE": ("text: str(纯小写或纯大写字母串,混合拒绝;基因组路长3-7)", "result/text: 大小写互转", {"text":"abc"}),
 "SYM_TONE_STRIP": ("text: str(拼音带调字母;基因组路只收带调字母串长3-7)", "result/text: 去声调文本", {"text":"āáǎà"}),
 "SYM_CATEGORY": ("text: str(单个符号)", "category: 符号类别", {"text":"A"}),
 "SYM_NEXT": ("text: str(清单内符号串;基因组路长3-7)", "result/text: 每符号后继", {"text":"abc"}),
 "EN_PAST_WORD": ("word: str(英文动词原形小写)", "past/result: 过去式;不规则查表,规则生成标注", {"word":"go"}),
 "ROUTE_GRID": ("grid: str[](#墙 .空 S起点 G终点) 或 width/height/start/goal/obstacles", "path: BFS最短路坐标列表; length", {"grid":["S.G"]}),
 "CALC": ("expr: str(+-*/%**括号,sqrt/abs/min/max/round,pi/e)", "result: 数值", {"expr":"1+2*3"}),
 "CONVERT": ("value: float, from: str, to: str(长度/重量/温度单位)", "result: 换算值", {"value":1,"from":"km","to":"m"}),
 "ASK": ("q: str(自然语言问题一句)", "路由判定: 确定性类直答/实时类给工具层/开放类拒绝不代答", {"q":"1+1等于几"}),
 "DATE": ("date: YYYY-MM-DD, days: int(可选), date2: YYYY-MM-DD(可选)", "weekday; plus_days; 间隔天数", {"date":"2026-12-26","days":1}),
 "STATS": ("values: float[](真实数字)", "sum/mean/median/min/max", {"values":[1,2,3]}),
 "EN_FORM": ("word: str, form: plural|comparative|superlative", "result: 词形;表外规则生成标trust低", {"word":"child","form":"plural"}),
 "BASE": ("value: str|int, from_base: int=10, to_base: int=2(2-36)", "result: 目标进制字符串", {"value":"255","from_base":10,"to_base":16}),
 "QUOTE": ("source: str+anchor: str(可带context扩边,多义给occurrence) 或 start_anchor+end_anchor;或 source_file: loop-ab内相对路径", "quote: 逐字原文段; start/end偏移; line_start/line_end; occurrences", {"source":"甲乙丙丁","anchor":"乙丙"}),
}
def main():
    p = os.path.join(HERE, "registry.json")
    d = json.load(open(p))
    for c in d["cores"]:
        op = c["id"][:-5] if c["id"].endswith("_CODE") else c["id"]
        assert op in SPEC, c["id"]
        inp, out, ex = SPEC[op]
        task = {"op": c["id"], **ex}
        CODE_OPS = {"COPY","SORT","LOOKUP","MATH_SUM","MATH_MEDIAN","MATH_PARITY","OCCLUDE","INTERVENE","PLAN","TOOLCALL","VERIFY","ZH_MEASURE","ASM_EXEC","RS_MATCH","SYM_COPY","SYM_CASE","SYM_TONE_STRIP","SYM_NEXT"}
        if c["type"] == "genome" and op in CODE_OPS:
            task = {"op": op, "core": "genome", **ex}
            out += " (基因组近似,双种子+验算门,trust见reliable)"
        elif c["id"].endswith("_CODE"):
            out += " (代码核exact,域外抛错拒绝)"
        c["interface"] = {"input": inp, "output": out,
                          "state": "单次调用,无跨调用状态",
                          "halt": "单次返回;域外/字段缺失 ok=false 拒绝,不猜",
                          "example_task": task}
        c.setdefault("version", 1)
        c.setdefault("enabled", True)
        c.setdefault("dependencies", ["cores/code_cores.py"] if c["id"].endswith("_CODE")
                     else [c["weights"]] if c.get("weights") else [])
    d["interface_filled"] = "2026-12-26 接口补齐:51核具体字段+example_task,check_registry.py逐个真调用验证"
    json.dump(d, open(p, "w"), ensure_ascii=False, indent=1)
    print("filled", len(d["cores"]))
if __name__ == "__main__":
    main()
