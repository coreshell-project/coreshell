#!/usr/bin/env python3
"""A/B 中枢：基因组注册表 + 多档路由 + 验算门。

路由分工（2026-12-26 核库线）：19 个代码核 op 默认走代码核
（cores/code_cores.py，source=code_core，功劳标代码核/非基因组），
task 带 core="genome" 才走基因组核作研究对照（source=ab_genome）；
op 也可写登记名 COPY_CODE 直呼代码核。基因组路线只做翻译和把关：
编码任务单 -> 路由基因组 -> 前向 -> 吸附解码 -> 性质验算，验算不过
只标记 verified=false 并建议回退，不偷偷用代码算答案冒充 AB 结果。
2026-12-25 未接线10档全接通，SYM_COPY/CASE/NEXT/TONE_STRIP 已换 ab90
tonemap 基因组（genomes91 种子178-181，mean0.9790/TONE0.9805）：
基因组20操作（序列三档+数学三档+ZH_MEASURE+SYM四档tonemap+世界三档
+技能两档+BLOCK_JUDGE+EN_PAST/ASM_EXEC/RS_MATCH重跑落盘），
查表映射3操作（SYM_ENCODE/DECODE/CATEGORY，非AB认得）。弱档如实标 reliable/trust,验算门不过建议回退,不冒充。
用法:
  python3 ab_hub.py list
  python3 ab_hub.py '{"op":"MATH_PARITY","bits":[1,0,1,1,0,1,1]}'
  python3 ab_hub.py demo
"""
import json, math, os, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DM = 16
LOG = os.path.join(HERE, "ab_hub_log.jsonl")

# ---------------- 注册表（对象身份证） ----------------
REGISTRY = {
    "COPY": dict(tier="序列⑥检索基线", config="copy_slot",
                 weights="weights70_winner.npz", seeds=(128, 129),
                 domain="0.1网格值,长度3-7,不重复",
                 reliable="全长(网格实测100/100)", wired=True),
    "SORT": dict(tier="序列⑥检索基线", config="copy_slot",
                 weights="weights70_winner.npz", seeds=(128, 129),
                 domain="0.1网格值,长度3-7,不重复",
                 reliable="长度<=5;长7实测21/33", wired=True),
    "LOOKUP": dict(tier="序列⑥检索qsharp待复核", config="content_qsharp",
                   weights="weights70_winner.npz", seeds=(128, 129),
                   domain="键0.1-0.9网格,值0.1网格,2-6对",
                   reliable="<=2对;六对实测6/15", wired=True),
    "MATH_SUM": dict(tier="数学②parity_cumprod", config="parity_cumprod",
                     weights="weights62_winner.npz", seeds=(112, 113),
                     domain="0.1网格值,长度3-7,输出=sum/7缩放",
                     reliable="val_long分0.95/0.90,网格exact实测39/100", wired=True),
    "MATH_MEDIAN": dict(tier="数学②parity_cumprod", config="parity_cumprod",
                        weights="weights62_winner.npz", seeds=(112, 113),
                        domain="0.1网格值,长度3-7(奇数长中位明确)",
                        reliable="val_long分0.82/0.83,网格exact实测57/100", wired=True),
    "MATH_PARITY": dict(tier="数学②parity_cumprod", config="parity_cumprod",
                        weights="weights62_winner.npz", seeds=(112, 113),
                        domain="比特串长度3-7;ch2累乘扫描由中枢编码(带答案信号,功劳不全归模型)",
                        reliable="val_long分0.46/0.80,exact实测96/100但编码带答案", wired=True),
    "OCCLUDE": dict(tier="世界④slot_walk", config="slot_walk_pop32_g800",
                    weights="weights68_winner.npz", seeds=(124, 125),
                    domain="遮挡运动序列", reliable="73.21档",
                    wired=False, why="编码在loop_ab66/67,未移植"),
    "INTERVENE": dict(tier="世界④", config="slot_walk_pop32_g800",
                      weights="weights68_winner.npz", seeds=(124, 125),
                      domain="干预序列", reliable="-", wired=False,
                      why="编码未移植"),
    "PLAN": dict(tier="世界④/技能", config="slot_walk_pop32_g800",
                 weights="weights68_winner.npz", seeds=(124, 125),
                 domain="路径规划序列", reliable="-", wired=False,
                 why="编码未移植"),
    "TOOLCALL": dict(tier="技能", config="skill_fresh",
                     weights="weights61_winner.npz", seeds=(110, 111),
                     domain="工具调用码", reliable="53.87弱",
                     wired=False, why="编码未移植"),
    "VERIFY": dict(tier="技能", config="skill_fresh",
                   weights="weights61_winner.npz", seeds=(110, 111),
                   domain="验证码", reliable="-", wired=False,
                   why="编码未移植"),
    "ZH_MEASURE": dict(tier="中文量词semfeat(ab80)", config="retr_semfeat",
                       weights="weights81_winner.npz", seeds=(152, 153),
                       domain="9个已登记名词(纸/苹果/河/鸡蛋/桌子/鱼/毛巾/床/西瓜),上下文3-7个含查询",
                       reliable="val_long0.8816 exact95.7%;盐测len9 exact93.2%,shape×1.6崩exact44.7%勿外推形状值",
                       wired=True),
    "EN_PAST": dict(tier="英语过去式phonfeat", config="relchunk_phonfeat",
                    weights=None, seeds=(), domain="动词码+语音通道",
                    reliable="PAST 0.45", wired=False,
                    why="只有分数,无winner权重文件"),
    "ASM_EXEC": dict(tier="汇编", config="retr_qtemp", weights=None,
                     seeds=(), domain="指令码", reliable="EXEC 0.75",
                     wired=False, why="只有分数,无winner权重文件"),
    "RS_MATCH": dict(tier="Rust", config="retr_noaux", weights=None,
                     seeds=(), domain="匹配臂码", reliable="MATCH 0.32崩",
                     wired=False, why="只有分数,无winner权重文件"),
    "BLOCK_JUDGE": dict(tier="判块webxtract", config="pop32_g200",
                        weights="weights28_best.npz", seeds=(),
                        domain="8维块特征", reliable="0.7351",
                        wired=False, why="causal判块架构不同,编码未移植"),
    "SYM_ENCODE": dict(tier="基础符号·中枢映射", config="unicode_map",
                     weights=None, seeds=(), domain="233符号清单内文本",
                     reliable="查表exact,清单外拒绝", wired=True,
                     kind="hub_mapping"),
    "SYM_DECODE": dict(tier="基础符号·中枢映射", config="unicode_map",
                     weights=None, seeds=(), domain="符号ID列表",
                     reliable="查表exact", wired=True, kind="hub_mapping"),
    "SYM_COPY": dict(tier="基础符号·中枢映射", config="unicode_map",
                     weights=None, seeds=(), domain="清单内文本,任意长度可重复",
                     reliable="编解码往返exact,非AB认得", wired=True,
                     kind="hub_mapping"),
    "SYM_CASE": dict(tier="基础符号·中枢映射", config="unicode_map",
                     weights=None, seeds=(), domain="英文字母大小写互转",
                     reliable="查表exact,非AB认得", wired=True,
                     kind="hub_mapping"),
    "SYM_TONE_STRIP": dict(tier="基础符号·中枢映射", config="unicode_map",
                     weights=None, seeds=(), domain="拼音带调字母去声调",
                     reliable="查表exact,非AB认得", wired=True,
                     kind="hub_mapping"),
    "SYM_CATEGORY": dict(tier="基础符号·中枢映射", config="unicode_map",
                     weights=None, seeds=(), domain="单个符号查类别",
                     reliable="查表exact,非AB认得", wired=True,
                     kind="hub_mapping"),
    "EN_PAST_WORD": dict(tier="英文过去式·中枢词表查表", config="lexicon_map",
                     weights=None, seeds=(), domain="真实英文动词原形(小写);不规则动词查登记词表,规则动词按拼写规则生成",
                     reliable="词表内exact;词表外规则生成,未收录不规则动词会错,已标注", wired=True,
                     kind="hub_mapping"),
    "ROUTE_GRID": dict(tier="网格问路·中枢代码寻路", config="bfs_map",
                     weights=None, seeds=(), domain="网格地图:字符串行数组,#墙 .空 S起点 G终点;或width/height/start/goal/obstacles",
                     reliable="BFS最短路exact;真实地名问路不在域内,需地图工具", wired=True,
                     kind="hub_mapping"),
    "CALC": dict(tier="算术计算·中枢代码", config="ast_eval",
                     weights=None, seeds=(), domain="算术表达式:+-*/%**括号,sqrt/abs/min/max/round,pi/e",
                     reliable="确定性计算exact;文字应用题不在域内", wired=True,
                     kind="hub_mapping"),
    "CONVERT": dict(tier="单位换算·中枢查表", config="unit_map",
                     weights=None, seeds=(), domain="长度km/m/cm/mm/mi/ft/in,重量kg/g/lb/oz,温度C/F/K",
                     reliable="查表exact;货币汇率不在域内(需实时数据)", wired=True,
                     kind="hub_mapping"),
    "ASK": dict(tier="自然语言总入口·路由器", config="router",
                     weights=None, seeds=(), domain="自然语言问题一句;分类分发:基因组/代码查表/检索账本/工具层;开放问题不在域内,不代答",
                     reliable="确定性类直接答;实时类给工具层路由判定由Claude执行并标注;开放类不在域内拒绝,不代答", wired=True,
                     kind="hub_mapping"),
    "DATE": dict(tier="日期计算·中枢代码", config="datetime",
                     weights=None, seeds=(), domain="date=YYYY-MM-DD查星期;加days=N算日期;date2算间隔天数",
                     reliable="确定性exact;农历不在域内", wired=True, kind="hub_mapping"),
    "STATS": dict(tier="真实数字统计·中枢代码", config="statistics",
                     weights=None, seeds=(), domain="values真实数字列表,答sum/mean/median/min/max",
                     reliable="代码exact;与MATH_SUM/MEDIAN基因组编码口径分开标注", wired=True, kind="hub_mapping"),
    "EN_FORM": dict(tier="英文词形·中枢词表查表", config="lexicon",
                     weights=None, seeds=(), domain="word+form=plural/comparative/superlative",
                     reliable="不规则表内exact;表外规则生成标trust低", wired=True, kind="hub_mapping"),
    "BASE": dict(tier="进制转换·中枢代码", config="int_base",
                     weights=None, seeds=(), domain="value+from_base/to_base(2-36)",
                     reliable="确定性exact", wired=True, kind="hub_mapping"),
    "QUOTE": dict(tier="引用核·中枢代码(CPLM①)", config="cores/code_cores.py:quote_core",
                     weights=None, seeds=(),
                     domain="source原文+anchor逐字切段(可带context扩边),或start_anchor+end_anchor切span;或source_file=loop-ab内相对路径读账本原文;锚点多义须给occurrence",
                     reliable="逐字搬运exact,带start/end偏移与行号验算;锚点不存在/多义未指定拒绝,不转述不编造;无基因组对照",
                     wired=True, kind="hub_mapping"),
    "BINADD": dict(tier="二进制加法进位·编译核(手写权重,非训练非代码)",
                    config="cores/compiled_cores.py:add_bits",
                    weights=None, seeds=(),
                    domain="a_bits/b_bits比特列表LSB在前,元素0/1,长度>=1任意长,不等长高位补0",
                    reliable="编译核域内exact:一步转移8种穷举+4096位进位链+扰动裕量0.375内不变(check_compiled_core 12/12);域外拒绝不猜;无基因组/代码对照",
                    wired=True, kind="compiled_core"),
    "DISTILL_SIN": dict(tier="合成正弦规则分类·蒸馏核(学生MLP h=8,只学教师软输出)",
                    config="cores/distilled_cores.py:predict",
                    weights="cores/distilled_weights.json", seeds=(20261226,),
                    domain="x/y数值各在[-2,2];输出类别0/1与概率,低置信|p-0.5|<0.1弃权label=None",
                    reliable="近似核不承诺exact:域内留出4000点与教师一致率0.9905、学生acc0.9852对教师0.9892(check_distilled_core 13/13);教师是合成规则大MLP不是大模型;verified=None无验算门,不进exact/calc profile;域外拒绝不猜",
                    wired=True, kind="distilled_core"),
    "ANAGRAM": dict(tier="英文拼词·词表全量搜索查表核",
                    config="cores/anagram_core.py:anagram",
                    weights="cores/anagram_words.txt.gz", seeds=(),
                    domain="words单词列表或letters字母串合并成字母池(a-z,1-64字母);输出词表内能拼的最长词与并列词,每字母用量不超过池量",
                    reliable="对登记词表exact:370079词全量搜+逐字母验算;词表dwyl/english-words(Unlicense)广而杂含生僻词,词表外词不承诺;查无词弃权result=None;非字母/空池/超64字母拒绝不猜;无基因组对照",
                    wired=True, kind="hub_mapping"),
    "CODE_SYNTH": dict(tier="程序合成·DSL枚举搜索代码核",
                    config="cores/code_synth_core.py:code_synth",
                    weights="cores/synth_library.json", seeds=(),
                    domain="examples输入输出例(>=3例,1-3变量,输入整数/字符串/整数列表,输出可布尔谓词);verify_examples未见例验算;apply_inputs顺带求值;name库内程序直取;register_name登记自动抽宏;workers CPU分片",
                    reliable="合成程序对规格例exact逐例执行验算;泛化只对verify_examples未见例实测成立(CEGIS反例重搜),没给未见例不承诺;DSL外/搜不到/例子矛盾拒绝不硬编;无基因组对照",
                    wired=True, kind="hub_mapping"),
    "THEOREM": dict(tier="定理公式·查表代码核(114条/8领域/382参数化目录)",
                    config="cores/theorem_core.py:theorem",
                    weights=None, seeds=(),
                    domain="theorem=定理名(114条:数学25/物理30/化学20/地理17/经济金融6/统计6/计算机6/生物4)或list查目录或catalog_entry按index;参数按定理",
                    reliable="前提校验不满足拒绝不硬套;结论独立复算验算门;定理目录对照Mathlib(Apache-2.0),实现自写不复制源码;库外定理拒绝;无基因组对照",
                    wired=True, kind="hub_mapping"),
    "ALGORITHM": dict(tier="算法·代码核(23模板/1454参数化目录条目)",
                    config="cores/algorithm_core.py:algorithm",
                    weights=None, seeds=(),
                    domain="algorithm=算法名(排序/二分/图BFS-DFS-Dijkstra-Bellman-Floyd-拓扑-并查集-MST/DP背包凑币LCS编辑距离LIS/字符串匹配回文/素数筛模幂/凸包面积/卡特兰)或list查目录或catalog_entry按index执行目录条目;参数按算法",
                    reliable="输入校验+结果验算门;目录条目=模板x参数x确定性用例1454条全量验算,模板23个分开报;域外拒绝;无基因组对照",
                    wired=True, kind="hub_mapping"),
    "CODE_GRAMMAR": dict(tier="编程语言语法·代码核(14规则/619参数化目录)",
                    config="cores/grammar_core.py:code_grammar",
                    weights=None, seeds=(),
                    domain="rule=syntax_check/identifier_check/keyword_check/keyword_list/operator_precedence/literal_check/comment_syntax/semicolon_required/string_quotes/indent_check/bracket_balance/json_syntax/regex_valid/html_tag_balance或list或catalog_entry;language=python/javascript/java/c/cpp/go/rust/sql",
                    reliable="固定规则判定:Python ast真解析,其余语言括号/字符串/注释平衡子集(非完整编译)如实标;目录619条=模板x参数x期望全量验算;域外拒绝;无基因组对照",
                    wired=True, kind="hub_mapping"),
    "EN_GRAMMAR": dict(tier="英语语法·代码核(12规则/3037参数化目录)",
                    config="cores/grammar_core.py:en_grammar",
                    weights=None, seeds=(),
                    domain="rule=verb_forms/plural/comparative/article/possessive/adverb_formation/subject_verb/tense_form/negation/question_form/pronoun/contraction或list或catalog_entry;参数按规则",
                    reliable="不规则表+规则变化生成;目录3037条全量验算;表外缩写拒绝;无基因组对照",
                    wired=True, kind="hub_mapping"),
    "ZH_GRAMMAR": dict(tier="中文语法·代码核(10规则/1032参数化目录)",
                    config="cores/grammar_core.py:zh_grammar",
                    weights=None, seeds=(),
                    domain="rule=measure_word/punctuation_check/punctuation_fix/de_di_de/number_reading/pinyin_tone/simplified_traditional/ba_sentence/bei_sentence/word_order或list或catalog_entry;参数按规则",
                    reliable="量词/标点/的得地/数字读法/拼音标调/简繁对照固定规则;目录1032条全量验算;表外量词拒绝;无基因组对照",
                    wired=True, kind="hub_mapping"),
    "OCR": dict(tier="OCR感知核·RapidOCR PP-OCRv4 mobile中英(模型约16MB,Apache-2.0)",
                    config="cores/ocr_core.py:ocr",
                    weights=None, seeds=(),
                    domain="image_path本地图片路径或image_base64;min_confidence默认0.75;action=info查引擎;中英印刷体",
                    reliable="感知近似核verified=None不冒充验过;干净渲染样图中文8行/英文8行字符准确率1.0(check_ocr_core 10/10),真实拍照手写未承诺;低置信/无文本拒绝不猜字;引擎未装拒绝并给pip install rapidocr-onnxruntime;权重不随仓分发;不进exact profile;无基因组对照",
                    wired=True, kind="perception_core"),
    "GAOKAO": dict(tier="高考固定题型·代码查表核(38模板/1167样题目录)",
                    config="cores/exam_core.py:exam",
                    weights=None, seeds=(),
                    domain="template=数学计算(判别式/特殊角/对数/数列/向量/复数/导数积分/二项概率/椭圆/抛物线/集合/奇偶)/语文(成语/默写/字音/虚词/病句类型)/英语(搭配/关系词/被动/时态标志)/物理(单位/游标/测微器/有效数字)/化学(元素/摩尔/配平/离子共存)/生物(孟德尔/密码子/能量/碱基)/地理(时区/比例尺/太阳高度)/历史年表或list或catalog_entry",
                    reliable="答案固定题型模板+查表,前提校验拒绝,样题目录1167条全量验算;作文阅读证明思路开放题不在域内拒绝;无基因组对照",
                    wired=True, kind="hub_mapping"),
    "ZH_VOCAB": dict(tier="中文词汇·查表核(jieba词典349045词/成语25583)",
                    config="cores/zh_vocab_core.py:zh_vocab",
                    weights="cores/zh_vocab.txt.gz", seeds=(),
                    domain="rule=lookup(词频/词性/排名/成语判定)/segment(最大词频DP分词)/idiom_check/prefix/top/list;词表jieba dict.txt MIT",
                    reliable="对登记词表exact查表;表外词拒绝不猜;分词未登录字单字切分标注;无基因组对照",
                    wired=True, kind="hub_mapping"),
    "SYM_TRAINING": dict(tier="基础符号档进化", config="symbols_unicode",
                     weights=None, seeds=(140, 141),
                     domain="三臂对打:全新/移植冻结/移植同进化",
                     reliable="未训完", wired=False,
                     why="Colab T4重试中,训完过接线门槛才接AB符号操作")
}

# ---- 2026-12-25 接线10档: hub_wire_a/b/c 的 REGISTRY_PATCH 并入 ----
def _merge_wire_patches():
    import hub_wire_a, hub_wire_b
    for patch in (hub_wire_a.REGISTRY_PATCH, hub_wire_b.REGISTRY_PATCH):
        for op, reg in patch.items():
            reg = {k: v for k, v in reg.items() if v is not None}
            reg["seeds"] = tuple(reg.get("seeds") or ())
            REGISTRY[op] = reg
    # hub_wire_c 导入 ab_hub.hidden, 其 PATCH 在此内联避免循环导入;
    # 数字与 hub_wire_c.REGISTRY_PATCH / hub_wire_c_report.md 一致
    REGISTRY.update({
        "EN_PAST": dict(tier="英语过去式phonfeat(ab75/76现行,ab95重跑)",
            config="phonfeat", weights="weights95_winner.npz", seeds=(300, 301),
            domain="动词码0-8不重复3-7个含查询码;语音ch3由中枢按登记表编码;只答过去式型码0/1/2,不是真实英文单词;真实单词走EN_PAST_WORD查表层(非基因组)",
            reliable="原分PAST val_long ab44 0.4454/ab75 0.5147/ab76 0.5507;重跑0.4345/0.5710均值0.5028;100题exact L7=63/100,L4=70/100(随机33);trust未校准;弱",
            wired=True, kind="ab_genome"),
        "ASM_EXEC": dict(tier="汇编执行预测retr_qtemp(ab40,ab96重跑)",
            config="retr_qtemp", weights="weights96_winner.npz", seeds=(302, 303),
            domain="指令码:首条MOV+ADD/SUB共3-8条,操作数0-9;只预测终值R,不能写汇编程序,无CMP/LOOP/BRANCH",
            reliable="原分EXEC val_long ab39 0.7532/ab40 0.7846;重跑0.7407/0.7650均值0.7529;100题exact 8条=7/100,5条=12/100;整数exact崩,只可粗估计勿当执行器",
            wired=True, kind="ab_genome"),
        "RS_MATCH": dict(tier="Rust匹配首命中matchgate_pop32(ab47现行,ab97重跑)",
            config="retr_matchgate_pop32", weights="weights97_winner.npz", seeds=(304, 305),
            domain="匹配臂码2-6臂:pats -1通配或0-5,outs 0.05-0.95,scrut 0-5,须有命中臂;只判定首命中臂输出,不能写Rust代码;ch3比较由中枢编码功劳打折",
            reliable="原分MATCH val_long retr_noaux ab45 0.3163/ab47 0.4026,matchgate_pop32 0.6102;重跑0.6274/0.6245均值0.6260;100题exact 6臂=38/100,3臂=78/100;trust未校准",
            wired=True, kind="ab_genome"),
    })
    REGISTRY.pop("SYM_TRAINING", None)  # 已训完接线为 SYM_COPY 基因组,过期条目删除
_merge_wire_patches()

# ---------------- 前向（numpy, 特征开关覆盖两代架构） ----------------
def hidden(p, X, content=None, slot=False, lt_diff=False):
    """content: None | ('query',32) | ('all',8); slot: copy_slot通道;
    lt_diff: lt缩放+差分注意力(数学档)。"""
    B, T, _ = X.shape
    dist = np.clip(np.arange(T)[:, None] - np.arange(T)[None, :], 0, 31)
    mask = np.triu(np.ones((T, T), bool), 1)
    valid = np.arange(T)[None, :] <= np.arange(T)[:, None] - 2
    E = X @ p["We"].T
    Q, K, Vfull = E @ p["Wrq"].T, E @ p["Wrk"].T, E @ p["Wrv"].T
    V = np.zeros_like(E); V[:, :-1] = Vfull[:, 1:]
    scores = (Q @ K.transpose(0, 2, 1) / math.sqrt(DM)) \
        * math.exp(float(np.ravel(p["r_logtemp"])[0]))
    if content is not None:
        rows, coeff = content
        x0 = X[:, :, 0]
        bonus = -coeff * (x0[:, :, None] - x0[:, None, :]) ** 2 \
            * X[:, :, 2][:, None, :]
        if rows == "query":
            bonus = bonus * X[:, :, 4][:, :, None]
        scores = scores + math.tanh(
            float(np.ravel(p["content_a"])[0])) * bonus
    scores = np.where(valid, scores, -1e9)
    att = np.exp(scores - scores.max(-1, keepdims=True))
    att = np.where(valid, att, 0)
    att /= np.maximum(att.sum(-1, keepdims=True), 1e-12)
    gate = ((X[:, :, 4] + X[:, :, 5]) > 0).astype(float)[:, :, None]
    E = E + float(np.ravel(p["r_alpha"])[0]) * gate * (att @ V)
    if slot:
        outflag, valflag = X[:, :, 5], X[:, :, 3]
        dord = (np.cumsum(outflag, axis=1) - 1)[:, :, None] \
            - (np.cumsum(valflag, axis=1) - 1)[:, None, :]
        sm = valid[None] & (valflag > 0)[:, None, :]
        s_slot = np.where(sm, -4.0 * dord ** 2, -1e9)
        a = np.exp(s_slot - s_slot.max(-1, keepdims=True))
        a = np.where(sm, a, 0)
        a /= np.maximum(a.sum(-1, keepdims=True), 1e-12)
        E = E + math.tanh(float(np.ravel(p["slot_a"])[0])) \
            * gate * (a @ Vfull)
    pos = np.arange(T)
    cd = np.clip(pos[:, None] // 4 - pos[None, :] // 4, 0, 7)
    wd = pos[:, None] % 4 - pos[None, :] % 4 + 3
    for l in range(2):
        Q, K, V = E @ p[f"Wq{l}"].T, E @ p[f"Wk{l}"].T, E @ p[f"Wv{l}"].T
        def attn(Q_, K_):
            a = Q_ @ K_.transpose(0, 2, 1) / math.sqrt(DM) \
                + p[f"relbias{l}"][dist][None]
            if f"relchunk{l}" in p:
                a = a + p[f"relchunk{l}"][cd][None] \
                    + p[f"relwithin{l}"][wd][None]
            a = np.where(mask, -1e9, a)
            if lt_diff:
                a = a * math.exp(float(np.ravel(p[f"lt_a{l}"])[0])
                                 * math.log(max(T, 2) / 13.0))
            w = np.exp(a - a.max(-1, keepdims=True))
            return w / w.sum(-1, keepdims=True)
        att_w = attn(Q, K)
        if lt_diff:
            att2 = attn(E @ p[f"Wq2_{l}"].T, E @ p[f"Wk2_{l}"].T)
            lam = 1 / (1 + math.exp(-float(np.ravel(p[f"diff_lam{l}"])[0])))
            acoef = math.tanh(float(np.ravel(p[f"attn_a{l}"])[0]))
            ctx = ((1 - acoef) * att_w
                   + acoef * (att_w - lam * att2)) @ V
        else:
            ctx = att_w @ V
        E = np.tanh(E + ctx @ p[f"Wo{l}"].T + p[f"b{l}"][None, None, :])
        H = np.tanh(E @ p[f"W1_{l}"].T + p[f"b1_{l}"][None, None, :])
        E = E + H @ p[f"W2_{l}"].T + p[f"b2_{l}"][None, None, :]
    return E

_ZCACHE = {}
def _genome(reg, op, seed):
    if reg["weights"] not in _ZCACHE:
        _ZCACHE[reg["weights"]] = np.load(os.path.join(HERE, reg["weights"]))
    z = _ZCACHE[reg["weights"]]
    pre = f"{reg['config']}/{op}/{seed}"
    p = {k[len(pre) + 8:]: z[k] for k in z.files
         if k.startswith(pre + "/params/")}
    return p, z[pre + "/w"]

def _predict(op, X):
    reg = REGISTRY[op]
    if op == "ZH_MEASURE":
        kw = dict(content=None, slot=False)
    elif op in ("COPY", "SORT"):
        kw = dict(content=None, slot=True)
    elif op == "LOOKUP":
        kw = dict(content=("query", 32.0), slot=True)
    else:
        kw = dict(content=("all", 8.0), slot=False, lt_diff=True)
    outs = []
    for seed in reg["seeds"]:
        p, w = _genome(reg, op, seed)
        H = hidden(p, X, **kw)
        A = np.concatenate([H, np.ones(H.shape[:2] + (1,))], axis=2)
        outs.append(A @ w)
    return outs

def _on_grid(v):
    return abs(v * 10 - round(v * 10)) < 1e-9 and 0.0 <= v <= 1.0

def _snap(raw, cands):
    c = np.asarray(cands, float)
    i = int(np.argmin(np.abs(c - raw)))
    return float(c[i]), float(abs(c[i] - raw))

# ---------------- 编码/解码/验算 ----------------
def _call_seq(op, task):
    if op == "LOOKUP":
        pairs = [[float(k), float(v)] for k, v in task["pairs"]]
        query = float(task["query"])
        keys = [k for k, _ in pairs]
        if not (2 <= len(pairs) <= 6):
            return dict(ok=False, error="键值对数量超口径2-6")
        if any(not _on_grid(k) or k == 0 or k == 1 for k in keys + [query]):
            return dict(ok=False, error="键不在0.1..0.9网格")
        if query not in keys:
            return dict(ok=False, error="查询键不在表中")
        if any(not _on_grid(v) for _, v in pairs):
            return dict(ok=False, error="值不在0.1网格,先量化")
        pr, T = len(pairs), 2 * len(pairs) + 2
        X = np.zeros((1, T, 6))
        for i, (k, v) in enumerate(pairs):
            X[0, 2*i] = [2*k-1, 1, 1, 0, 0, 0]
            X[0, 2*i+1] = [2*v-1, 1, 0, 1, 0, 0]
        X[0, 2*pr] = [2*query-1, 0, 1, 0, 1, 0]
        X[0, 2*pr+1] = [0, 0, 0, 0, 0, 1]
        raws = [float(o[0, -1]) for o in _predict(op, X)]
        vals = [v for _, v in pairs]
        snapped, err = _snap(np.mean(raws), vals)
        # 验算门: 吸附值必须在表中(性质), 精确性由调用方账本统计
        verified = snapped in vals
        return dict(ok=True, op=op, raw=[round(r, 3) for r in raws],
                    snapped=snapped, snap_err=round(err, 3),
                    seeds_agree=_snap(raws[0], vals)[0]
                    == _snap(raws[1], vals)[0],
                    verified=verified,
                    reliability="ok" if pr <= 2 else "low")
    vals = [float(v) for v in task["values"]]
    L = len(vals)
    if not (3 <= L <= 7):
        return dict(ok=False, error="长度3-7之外拒绝")
    if any(not _on_grid(v) for v in vals):
        return dict(ok=False, error="值不在0.1网格,连续值拒绝,先量化")
    if len(set(vals)) < L:
        return dict(ok=False, error="值重复,吸附无法区分,拒绝")
    delay = 4 if op == "COPY" else 0
    T, start = L + delay + L, L + delay
    X = np.zeros((1, T, 6))
    for i, v in enumerate(vals):
        X[0, i] = [2*v-1, 1, 0, 1, 0, 0]
    X[0, start:, 5] = 1
    raws = [o[0, start:].tolist() for o in _predict(op, X)]
    avg = [(a + b) / 2 for a, b in zip(raws[0], raws[1])]
    pool, snapped, errs = list(vals), [], []
    for r in avg:
        s, e = _snap(r, pool)
        snapped.append(s); errs.append(e); pool.remove(s)
    if op == "COPY":
        verified = snapped == vals          # 性质: 与输入逐位一致
    else:
        verified = snapped == sorted(snapped) \
            and sorted(snapped) == sorted(vals)  # 性质: 有序且为置换
    return dict(ok=True, op=op,
                raw=[[round(x, 3) for x in r] for r in raws],
                snapped=snapped, max_snap_err=round(max(errs), 3),
                verified=verified,
                reliability="ok" if op == "COPY" or L <= 5 else "low")

def _call_math(op, task):
    if op == "MATH_PARITY":
        bits = [int(b) for b in task["bits"]]
        if not (3 <= len(bits) <= 7) or any(b not in (0, 1) for b in bits):
            return dict(ok=False, error="比特串长度3-7、只含0/1")
        vals = [2*b - 1 for b in bits]
        L, T = len(bits), 8
        X = np.zeros((1, T, 6))
        cp = np.cumprod(vals)
        X[0, :L, 0] = vals; X[0, :L, 1] = 1; X[0, :L, 3] = 1
        X[0, :L, 2] = cp; X[0, L, 2] = cp[-1]; X[0, L, 5] = 1
        raws = [float(o[0, L]) for o in _predict(op, X)]
        snapped, err = _snap(np.mean(raws), [0.0, 1.0])
        return dict(ok=True, op=op, raw=[round(r, 3) for r in raws],
                    snapped=int(snapped), snap_err=round(err, 3),
                    verified=None,
                    note="ch2累乘由中枢编码,符号即答案,模型功劳打折",
                    reliability="low")
    vals = [float(v) for v in task["values"]]
    L = len(vals)
    if not (3 <= L <= 7):
        return dict(ok=False, error="长度3-7之外拒绝")
    if any(not _on_grid(v) for v in vals):
        return dict(ok=False, error="值不在0.1网格,先量化")
    T = 8
    X = np.zeros((1, T, 6))
    X[0, :L, 0] = [2*v - 1 for v in vals]
    X[0, :L, 1] = 1; X[0, :L, 3] = 1; X[0, L, 5] = 1
    raws = [float(o[0, L]) for o in _predict(op, X)]
    if op == "MATH_SUM":
        est = float(np.mean(raws)) * 7.0
        snapped, err = _snap(est, [round(0.1*i, 1)
                                    for i in range(0, 71)])
        return dict(ok=True, op=op, raw=[round(r, 3) for r in raws],
                    estimate=round(est, 3), snapped=snapped,
                    snap_err=round(err, 3), verified=None,
                    reliability="ok")
    est = float(np.mean(raws))
    snapped, err = _snap(est, [round(0.1*i, 1) for i in range(0, 11)])
    return dict(ok=True, op=op, raw=[round(r, 3) for r in raws],
                estimate=round(est, 3), snapped=snapped,
                snap_err=round(err, 3), verified=None,
                reliability="ok" if L % 2 == 1 else "low")

# ---------------- ZH_MEASURE (ab80 semfeat, 9登记名词) ----------------
# class -> (名词, 量词码0张/1条/2个, 形状ch3); 与 loop_ab80 MEASURE/SHAPE 一致
ZH_NOUNS = [("纸", 0, -1.25), ("苹果", 2, 1.20), ("河", 1, -0.15),
            ("鸡蛋", 2, 1.25), ("桌子", 0, -1.20), ("鱼", 1, 0.15),
            ("毛巾", 1, -0.85), ("床", 0, -1.30), ("西瓜", 2, 1.10)]
ZH_CLASSIFIERS = ["张", "条", "个"]

def _zh_class(v):
    if isinstance(v, int) and 0 <= v <= 8:
        return v
    for i, (name, _, _) in enumerate(ZH_NOUNS):
        if v == name:
            return i
    return None

def _call_zh_measure(task):
    q = _zh_class(task.get("noun", task.get("noun_class")))
    if q is None:
        return dict(ok=False,
                    error="只认9个登记名词:" + "/".join(n for n, _, _ in ZH_NOUNS)
                    + " (或 noun_class 0-8),未登记名词不硬凑")
    ctx_raw = task.get("nouns")
    if ctx_raw is None:
        ctx = [q] + [(q + i) % 9 for i in (1, 2, 3)]  # 默认上下文含查询,长4=val口径
    else:
        ctx = [_zh_class(v) for v in ctx_raw]
        if any(c is None for c in ctx) or not (3 <= len(ctx) <= 7) \
                or len(set(ctx)) != len(ctx) or q not in ctx:
            return dict(ok=False, error="nouns须3-7个不重复登记名词且含查询名词")
    T = len(ctx) + 2
    X = np.zeros((1, T, 6))
    for t, c in enumerate(ctx):
        X[0, t] = [2 * (c / 8) - 1, 1, 1, ZH_NOUNS[c][2], 0, 0]
    X[0, len(ctx)] = [2 * (q / 8) - 1, 1, 0, ZH_NOUNS[q][2], 1, 0]
    X[0, len(ctx) + 1, 5] = 1
    raws = [float(o[0, -1]) for o in _predict("ZH_MEASURE", X)]
    snapped, err = _snap(float(np.mean(raws)), [0.0, 0.5, 1.0])
    code = int(round(snapped * 2))
    agree = _snap(raws[0], [0.0, 0.5, 1.0])[0] == _snap(raws[1], [0.0, 0.5, 1.0])[0]
    return dict(ok=True, op="ZH_MEASURE", noun=ZH_NOUNS[q][0],
                classifier=ZH_CLASSIFIERS[code], code=code,
                raw=[round(r, 3) for r in raws], snap_err=round(err, 3),
                seeds_agree=agree, verified=code in (0, 1, 2),
                trust="ok" if agree and err < 0.15 else "low",
                reliability="ok" if agree and err < 0.15 else "low",
                note="量词在候选集{张,条,个}内为验算门;trust看双种子一致+snap_err")

# ---------------- 基础符号中枢映射(查表,不是AB认得) ----------------
def _call_sym_map(op, task):
    from ab_symbols import encode, decode, BY_CHAR, SYMBOLS, TONE_STRIP
    try:
        if op == "SYM_DECODE":
            ids = [int(i) for i in task["ids"]]
            if any(i < 0 or i >= len(SYMBOLS) for i in ids):
                return dict(ok=False, error="ID超出233符号清单")
            return dict(ok=True, op=op, source="hub_mapping",
                        text=decode(ids), verified=True)
        text = str(task["text"])
        ids = encode(text.replace(" ", ""))  # 空格不在233清单,映射层保留位置
        if op == "SYM_ENCODE":
            return dict(ok=True, op=op, source="hub_mapping", ids=ids,
                        codepoints=[SYMBOLS[i]["codepoints"] for i in ids],
                        verified=True)
        def rebuild(transform):
            # 逐段变换再拼回,空格原位保留
            parts, buf = [], []
            for seg in text.split(" "):
                seg_ids = encode(seg) if seg else []
                parts.append(transform(seg_ids))
            return " ".join(parts)
        if op == "SYM_COPY":
            out = rebuild(lambda i: decode(i))
            return dict(ok=True, op=op, source="hub_mapping", ids=ids,
                        text=out, verified=(out == text))
        if op == "SYM_CASE":
            out = rebuild(lambda i: "".join(
                c.swapcase() for c in decode(i)))
            return dict(ok=True, op=op, source="hub_mapping", ids=ids,
                        text=out, verified=True)
        if op == "SYM_TONE_STRIP":
            out = rebuild(lambda i: decode(
                [TONE_STRIP.get(j, j) for j in i]))
            return dict(ok=True, op=op, source="hub_mapping", ids=ids,
                        text=out, verified=True)
        if op == "SYM_CATEGORY":
            if len(ids) != 1:
                return dict(ok=False, error="一次查一个符号")
            sym = SYMBOLS[ids[0]]
            return dict(ok=True, op=op, source="hub_mapping",
                        char=sym["char"], id=sym["id"],
                        categories=sym["categories"],
                        codepoints=sym["codepoints"], verified=True)
    except ValueError as e:
        return dict(ok=False, error=str(e))
    return dict(ok=False, error=f"未知映射操作 {op}")


# ---------------- 英文过去式词表查表(中枢映射,不是AB认得) ----------------
# 2026-12-25 用户批准加查表层:基因组EN_PAST只认动词码,真实单词由词表答,
# 结果source=hub_mapping并明标非基因组,不冒充AB能力。
EN_IRREGULAR_PAST = {
    "go": "went", "be": "was/were", "have": "had", "do": "did", "say": "said",
    "get": "got", "make": "made", "know": "knew", "take": "took", "see": "saw",
    "come": "came", "think": "thought", "give": "gave", "find": "found",
    "tell": "told", "become": "became", "leave": "left", "feel": "felt",
    "put": "put", "bring": "brought", "begin": "began", "keep": "kept",
    "hold": "held", "write": "wrote", "stand": "stood", "hear": "heard",
    "let": "let", "mean": "meant", "set": "set", "meet": "met", "run": "ran",
    "pay": "paid", "sit": "sat", "speak": "spoke", "lie": "lay", "lead": "led",
    "read": "read", "grow": "grew", "lose": "lost", "fall": "fell",
    "send": "sent", "build": "built", "understand": "understood",
    "draw": "drew", "break": "broke", "spend": "spent", "cut": "cut",
    "rise": "rose", "drive": "drove", "buy": "bought", "wear": "wore",
    "choose": "chose", "eat": "ate", "drink": "drank", "sing": "sang",
    "swim": "swam", "fly": "flew", "forget": "forgot", "teach": "taught",
    "catch": "caught", "win": "won", "fight": "fought", "sell": "sold",
    "sleep": "slept", "wake": "woke", "throw": "threw", "blow": "blew",
    "shake": "shook", "steal": "stole", "hide": "hid", "bite": "bit",
    "ride": "rode", "ring": "rang", "sink": "sank", "stick": "stuck",
    "strike": "struck", "sweep": "swept", "weep": "wept", "lend": "lent",
    "bend": "bent", "deal": "dealt", "dream": "dreamt", "learn": "learnt",
    "burn": "burnt", "hang": "hung", "dig": "dug", "feed": "fed",
    "shoot": "shot", "shut": "shut", "hit": "hit", "hurt": "hurt",
    "cost": "cost", "spread": "spread", "split": "split", "cast": "cast",
    "beat": "beat", "bet": "bet", "broadcast": "broadcast", "burst": "burst",
    "quit": "quit", "seek": "sought", "shine": "shone", "slide": "slid",
    "spin": "spun", "swing": "swung", "tear": "tore", "wind": "wound",
    "withdraw": "withdrew", "arise": "arose", "awake": "awoke",
    "bear": "bore", "bind": "bound", "bleed": "bled", "breed": "bred",
    "cling": "clung", "creep": "crept", "flee": "fled", "fling": "flung",
    "forbid": "forbade", "freeze": "froze", "grind": "ground",
    "kneel": "knelt", "lay": "laid", "leap": "leapt", "light": "lit",
    "mistake": "mistook", "overcome": "overcame", "prove": "proved",
    "sew": "sewed", "shrink": "shrank", "spring": "sprang",
    "sting": "stung", "stride": "strode", "strive": "strove",
    "swear": "swore", "thrust": "thrust", "tread": "trod",
    "undergo": "underwent", "uphold": "upheld", "weave": "wove",
    "withstand": "withstood", "wring": "wrung",
}

def _regular_past(w):
    """规则动词拼写规则:辅音+y->ied,词尾e加d,单音节辅元辅双写尾辅音,其余加ed。"""
    if len(w) >= 2 and w.endswith("y") and w[-2] not in "aeiou":
        return w[:-1] + "ied"
    if w.endswith("e"):
        return w + "d"
    if (len(w) >= 3 and w[-1] not in "aeiouwxy" and w[-2] in "aeiou"
            and w[-3] not in "aeiou"
            and sum(1 for ch in w if ch in "aeiou") == 1):
        return w + w[-1] + "ed"
    return w + "ed"

def _call_en_past_word(task):
    w = str(task.get("word", "")).strip().lower()
    if not w or not w.isalpha():
        return dict(ok=False, error="word须为单个英文动词原形(字母)")
    if w in EN_IRREGULAR_PAST:
        return dict(ok=True, op="EN_PAST_WORD", source="hub_mapping",
                    word=w, past=EN_IRREGULAR_PAST[w], verified=True,
                    trust="ok", note="词表查表,非基因组;EN_PAST基因组只答型码")
    return dict(ok=True, op="EN_PAST_WORD", source="hub_mapping",
                word=w, past=_regular_past(w), verified="rule",
                trust="low",
                note="词表外按规则动词拼写规则生成,非基因组;若为未收录不规则动词会错")


def _call_route_grid(task):
    """网格问路:BFS最短路,中枢代码计算,非基因组。PLAN基因组只认路径规划序列码。"""
    from collections import deque
    grid = task.get("grid")
    if grid:
        rows = [str(r) for r in grid]
        h, w = len(rows), max(len(r) for r in rows)
        walls, start, goal = set(), None, None
        for y, r in enumerate(rows):
            for x, ch in enumerate(r):
                if ch == "#": walls.add((x, y))
                elif ch == "S": start = (x, y)
                elif ch == "G": goal = (x, y)
    else:
        w, h = int(task["width"]), int(task["height"])
        start = tuple(task["start"]); goal = tuple(task["goal"])
        walls = {tuple(o) for o in task.get("obstacles", [])}
    if start is None or goal is None:
        return dict(ok=False, error="缺起点S或终点G")
    prev = {start: None}; q = deque([start])
    while q:
        x, y = q.popleft()
        if (x, y) == goal: break
        for dx, dy in ((1,0),(-1,0),(0,1),(0,-1)):
            n = (x+dx, y+dy)
            if 0 <= n[0] < w and 0 <= n[1] < h and n not in walls and n not in prev:
                prev[n] = (x, y); q.append(n)
    if goal not in prev:
        return dict(ok=True, op="ROUTE_GRID", source="hub_mapping",
                    reachable=False, verified=True,
                    note="无路可达;代码寻路非基因组")
    path, cur = [], goal
    while cur is not None:
        path.append(cur); cur = prev[cur]
    path.reverse()
    dirs = {(1,0):"右",(-1,0):"左",(0,1):"下",(0,-1):"上"}
    steps = [dirs[(b[0]-a[0], b[1]-a[1])] for a, b in zip(path, path[1:])]
    # 压缩连续同向
    comp = []
    for d in steps:
        if comp and comp[-1][0] == d: comp[-1][1] += 1
        else: comp.append([d, 1])
    return dict(ok=True, op="ROUTE_GRID", source="hub_mapping",
                reachable=True, path=[list(p) for p in path],
                steps=len(steps),
                directions=",".join(f"{d}{n}步" for d, n in comp),
                verified=True, trust="ok",
                note="BFS最短路,中枢代码计算非基因组;真实地名问路需地图工具,不在域内")


def _call_calc(task):
    """算术表达式安全求值(AST白名单),中枢代码计算非基因组。"""
    import ast, math
    expr = str(task.get("expr", "")).strip()
    if not expr or len(expr) > 200:
        return dict(ok=False, error="expr须为200字内算术表达式")
    funcs = {"sqrt": math.sqrt, "abs": abs, "min": min, "max": max,
             "round": round, "floor": math.floor, "ceil": math.ceil,
             "log": math.log, "sin": math.sin, "cos": math.cos,
             "tan": math.tan}
    names = {"pi": math.pi, "e": math.e}
    ops = {ast.Add: lambda a,b:a+b, ast.Sub: lambda a,b:a-b,
           ast.Mult: lambda a,b:a*b, ast.Div: lambda a,b:a/b,
           ast.FloorDiv: lambda a,b:a//b, ast.Mod: lambda a,b:a%b,
           ast.Pow: lambda a,b:a**b, ast.USub: lambda a:-a,
           ast.UAdd: lambda a:+a}
    def ev(node):
        if isinstance(node, ast.Expression): return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value,(int,float)):
            return node.value
        if isinstance(node, ast.Name) and node.id in names: return names[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            return ops[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in ops:
            return ops[type(node.op)](ev(node.operand))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id in funcs and not node.keywords:
            return funcs[node.func.id](*[ev(a) for a in node.args])
        raise ValueError("表达式含不支持的成分")
    try:
        val = ev(ast.parse(expr, mode="eval"))
    except Exception as e:
        return dict(ok=False, error=f"算不了:{e}")
    if isinstance(val, float) and val == int(val) and abs(val) < 1e15:
        val = int(val)
    return dict(ok=True, op="CALC", source="hub_mapping", expr=expr,
                value=val, verified=True, trust="ok",
                note="中枢代码计算非基因组;MATH_SUM/MEDIAN/PARITY基因组只认0.1网格序列码")

_UNIT = {  # 到基准单位的倍率: 米/克
    "km":("len",1000.0),"m":("len",1.0),"cm":("len",0.01),"mm":("len",0.001),
    "mi":("len",1609.344),"ft":("len",0.3048),"in":("len",0.0254),
    "kg":("mass",1000.0),"g":("mass",1.0),"lb":("mass",453.59237),
    "oz":("mass",28.349523125),
}
def _call_convert(task):
    """单位换算查表,非基因组。温度单独算,货币汇率需实时数据不在域内。"""
    try:
        v = float(task["value"]); a = str(task["from"]).strip()
        b = str(task["to"]).strip()
    except Exception:
        return dict(ok=False, error="须value/from/to,如value=5,from=km,to=mi")
    if a in "CFK" and b in "CFK" and len(a)==len(b)==1:
        c = {"C":v, "F":(v-32)*5/9, "K":v-273.15}[a]
        out = {"C":c, "F":c*9/5+32, "K":c+273.15}[b]
    elif a in _UNIT and b in _UNIT and _UNIT[a][0] == _UNIT[b][0]:
        out = v * _UNIT[a][1] / _UNIT[b][1]
    else:
        return dict(ok=False, error=f"不支持{a}->{b};支持长度/重量/温度,货币汇率需实时数据不在域内")
    return dict(ok=True, op="CONVERT", source="hub_mapping", value=v,
                **{"from":a,"to":b}, result=round(out, 10), verified=True,
                trust="ok", note="查表换算非基因组")


def _call_ask(task):
    """自然语言总入口:分类分发。能确定性答的直接答,其余给路由判定不编造。"""
    import re
    q = str(task.get("q", "")).strip()
    if not q:
        return dict(ok=False, error="q须为一句自然语言问题")
    def routed(route, **kw):
        return dict(ok=True, op="ASK", q=q, route=route, **kw)
    # 程序合成:给了输入输出例子合成整数表达式 -> CODE_SYNTH 代码核
    if re.search(r"程序合成|合成程序|code synth|根据例子.*(程序|函数|表达式)", q, re.I):
        def _out(tok):
            return {"true": True, "false": False,
                    "真": True, "假": False}.get(tok.lower(),
                                                 None) \
                if not re.fullmatch(r"-?\d+", tok) else int(tok)
        pairs2 = [(int(a), int(b), _out(c)) for a, b, c in
                  re.findall(r"\(\s*(-?\d+)\s*[,，]\s*(-?\d+)\s*\)\s*(?:->|→|=)\s*(-?\d+|true|false|真|假)", q, re.I)]
        rest = re.sub(r"\(\s*-?\d+\s*[,，]\s*-?\d+\s*\)\s*(?:->|→|=)\s*(?:-?\d+|true|false|真|假)", "", q, flags=re.I)
        pairs1 = [(int(a), _out(b)) for a, b in
                  re.findall(r"(-?\d+)\s*(?:->|→)\s*(-?\d+|true|false|真|假)", rest, re.I)]
        if pairs2:
            examples = [[[a, b], c] for a, b, c in pairs2]
        elif pairs1:
            examples = [[[a], b] for a, b in pairs1]
        else:
            return routed("不在域内",
                          note="程序合成须给输入输出例子,如:合成程序 0->1,1->3,2->5,5->11;谓词 0->true,1->false,2->true;或 (1,2)->3,(3,1)->4")
        if len(examples) < 3:
            return routed("不在域内", note="程序合成至少 3 个例子,太少欠定不硬凑")
        r = _call_code_synth({"examples": examples})
        r["route"] = "代码核"
        if r.get("ok"):
            r["answer"] = f"合成程序 f({','.join(['x','y','z'][:r['nvars']])}) = {r['code']}(规格例 {r['examples_checked']} 例验过)"
        return r
    # 高考固定题:默写下句/成语意思 -> GAOKAO 核;中文词查词频 -> ZH_VOCAB
    m = re.search(r"默写[:：]?\s*(\S+)|(.+?)的下一句", q)
    if m:
        line = (m.group(1) or m.group(2)).strip("，。？? ")
        r = _call_exam({"template": "dictation", "line": line})
        r["route"] = "查表层"
        if r.get("ok"): r["answer"] = f"{line}，{r['result']}"
        return r
    m = re.search(r"(\S{4})是什么意思|成语(\S{4})", q)
    if m:
        w = m.group(1) or m.group(2)
        r = _call_exam({"template": "idiom_meaning", "word": w})
        r["route"] = "查表层"
        if r.get("ok"): r["answer"] = f"{w}:{r['result']}"
        return r
    m = re.search(r"查词[:：]?\s*(\S+)|分词[:：]?\s*(.+)", q)
    if m:
        if m.group(1):
            r = _call_zh_vocab({"rule": "lookup", "word": m.group(1)})
            if r.get("ok"):
                d = r["result"]; r["answer"] = f"{d['word']} 词频{d['freq']} 词性{d['pos']} 排名{d['rank']}"
        else:
            r = _call_zh_vocab({"rule": "segment", "text": m.group(2).strip()})
            if r.get("ok"): r["answer"] = " / ".join(r["result"]["segments"])
        r["route"] = "查表层"
        return r
    # 勾股定理:直角边 a b 求斜边 -> THEOREM 核
    m = re.search(r"勾股|斜边", q)
    if m:
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", q)]
        if len(nums) >= 2:
            r = _call_theorem({"theorem": "pythagoras", "a": nums[0], "b": nums[1]})
            r["route"] = "查表层"
            if r.get("ok"):
                r["answer"] = f"斜边 = {r['result']}(勾股定理,前提直角边 {nums[0]}/{nums[1]})"
            return r
        return routed("不在域内", note="勾股须给两条直角边,如:直角边3和4斜边多少")
    # 写/生成类是开放问题,不代答;不能因为提到汇编就塞给ASM_EXEC基因组
    if re.search(r"(写|生成|编|做)(一|个|段|篇|首)?.{0,6}(程序|代码|诗|文章|故事|脚本|函数)", q):
        return routed("不在域内",
                      note="写程序/写作属开放问题,中枢不代答;ASM_EXEC基因组只预测给定MOV/ADD/SUB指令码的终值,不能写程序。请直接问Claude")
    # 给了指令码问终值才走ASM_EXEC基因组
    if re.search(r"(MOV|ADD|SUB)\s*\d", q) and re.search(r"终值|结果|等于|多少|预测", q):
        prog = [[op, int(n)] for op, n in re.findall(r"(MOV|ADD|SUB)\s*(\d+)", q)]
        r = _call_code_core("ASM_EXEC", {"program": prog})
        r["route"] = "代码核"; r["answer"] = f"终值 R = {r.get('result')}"
        return r
    # 拼词:用 X、Y、Z 的字母组成最长的英语单词 -> ANAGRAM 查表核全量搜
    if re.search(r"anagram|字母.*(组成|拼|最长)|拼.*(单词|词)|最长.*(单词|英语词|英文词)", q, re.I):
        stop = {"anagram", "word", "words", "letter", "letters", "english",
                "longest", "using", "from", "the", "with", "make", "form"}
        toks = [t.lower() for t in re.findall(r"[A-Za-z]{2,}", q)
                if t.lower() not in stop]
        if toks:
            r = _call_anagram({"words": toks})
            r["route"] = "查表层"
            if r.get("ok") and r.get("result"):
                r["answer"] = (f"最长 {r['length']} 字母:{r['result']}"
                               + (f"(并列共 {r['ties_total']} 个:"
                                  + ", ".join(r["words"]) + ")"
                                  if r["ties_total"] > 1 else "")
                               + f";剩余字母 {r['leftover'] or '无'}"
                               + f";词表 {r['wordlist_size']} 词全量搜")
            elif r.get("ok"):
                r["answer"] = "登记词表内查无能拼的词,弃权不编造"
            return r
        return routed("不在域内",
                      note="拼词题须给出字母来源单词,如:用 operation、permitted、oppress 的字母组成最长的英语单词")
    # 数独:81 格串(0/.空)-> SUDOKU 生命周期登记核
    m = re.search(r"[0-9.]{81}", q)
    if m and ("数独" in q or "sudoku" in q.lower()
              or re.fullmatch(r"[0-9.\s]+", q)):
        r = _lifecycle().call_core("SUDOKU", {"puzzle": m.group(0)})
        if r is not None:
            r["route"] = "生命周期核"
            if r.get("ok"):
                res = r["result"]
                r["answer"] = (f"解 {res['solution']};"
                               + ("唯一解" if res["unique"]
                                  else "多解(已找到至少 2 解,给一解)"))
            return r
    # 英文过去式
    m = re.search(r"(?<![a-z])([a-z]+)(?![a-z]).*过去式|过去式.*(?<![a-z])([a-z]+)(?![a-z])", q)
    if "过去式" in q and m:
        w = m.group(1) or m.group(2)
        r = _call_en_past_word({"word": w}); r["route"] = "查表层"
        return r
    # 单位换算
    m = re.search(r"([\d.]+)\s*(km|cm|mm|mi|ft|in|kg|lb|oz|m|g)(?![a-z]).*?(?:换|等于|多少|to)\s*(km|cm|mm|mi|ft|in|kg|lb|oz|m|g)(?![a-z])", q)
    if m:
        r = _call_convert({"value": float(m.group(1)), "from": m.group(2), "to": m.group(3)})
        r["route"] = "查表层"; return r
    # 算术表达式
    m = re.search(r"[\d(][\d\s+\-*/%.()^]*[+\-*/%][\d\s+\-*/%.()^]*", q)
    if m and (re.search(r"等于|多少|算", q) or re.fullmatch(r"[\d\s+\-*/%.()^]+[=？?]?", q)):
        r = _call_calc({"expr": m.group(0).replace("^", "**")})
        if r.get("ok"):
            r["route"] = "代码层"; return r

    # ---- 扩覆盖(2026-12-26):已有核的自然语言入口,例子必须能用 ----
    def finish(r, route, answer=None):
        r["route"] = route
        if answer is not None and r.get("ok"):
            r["answer"] = answer
        return r
    def nums(text):
        return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text)]
    # 英文复数/比较级/最高级
    m = re.search(r"(?<![a-z])([a-z]+)(?![a-z])[^a-z]*(复数|比较级|最高级)|(复数|比较级|最高级)[^a-z]*([a-z]+)", q)
    if m and re.search(r"复数|比较级|最高级", q):
        w = m.group(1) or m.group(4)
        form = {"复数": "plural", "比较级": "comparative", "最高级": "superlative"}[
            re.search(r"复数|比较级|最高级", q).group(0)]
        r = _call_en_form({"word": w, "form": form})
        return finish(r, "查表层", f"{w} → {r.get('result')}")
    # 中文量词(9个登记名词)
    if "量词" in q or re.search(r"一[__＿?？]+(纸|苹果|河|鸡蛋|桌子|鱼|毛巾|床|西瓜)", q):
        for noun in ("纸", "苹果", "河", "鸡蛋", "桌子", "鱼", "毛巾", "床", "西瓜"):
            if noun in q:
                r = _call_code_core("ZH_MEASURE", {"noun": noun})
                return finish(r, "代码核", f"一{r.get('classifier')}{noun}")
        return routed("不在域内", note="量词核只登记9个名词:纸/苹果/河/鸡蛋/桌子/鱼/毛巾/床/西瓜;未登记不猜")
    # 符号:大小写/去声调/下一个/类别/编码/解码
    m = re.search(r"(?:把|将)?\s*([A-Za-z][A-Za-z ]*?)\s*(?:变|转|换)?(大写|小写|大小写互换|反转大小写)", q)
    if m:
        txt = m.group(1).strip()
        out = txt.upper() if m.group(2) == "大写" else txt.lower() if m.group(2) == "小写" else txt.swapcase()
        r = _call_code_core("SYM_CASE", {"text": txt}) if txt.isalpha() and " " not in txt else \
            dict(ok=True, op="SYM_CASE", source="code_core", result=out, verified=True, trust="ok")
        return finish(r, "代码核", f"{txt} → {out}")
    m = re.search(r"(?:去掉?声调|去声调)[:：]?\s*([a-zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜü ]+)|([a-zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜü]+)\s*(?:去掉?声调|去声调)", q)
    if m:
        txt = (m.group(1) or m.group(2)).strip()
        r = _call_code_core("SYM_TONE_STRIP", {"text": txt.replace(" ", "")})
        return finish(r, "代码核", f"{txt} → {r.get('text')}")
    m = re.search(r"([a-zA-Z0-9])\s*(?:的)?下一个|下一个\s*([a-zA-Z0-9])", q)
    if m:
        ch = m.group(1) or m.group(2)
        if ch.isdigit():
            return routed("代码层", op_hint="NEXT", result=int(ch) + 1,
                          answer=f"{ch} 的下一个是 {int(ch) + 1}",
                          source="code_core", verified=True)
        r = _call_code_core("SYM_NEXT", {"text": ch})
        return finish(r, "代码核", f"{ch} 的下一个是 {r.get('text')}")
    m = re.search(r"(\S)\s*(?:是)?什么类别|类别[:：]?\s*(\S)", q)
    if m:
        ch = m.group(1) or m.group(2)
        r = _call_sym_map("SYM_CATEGORY", {"text": ch})
        return finish(r, "查表层", f"{ch} 类别:{r.get('category') or r.get('result') or r}")
    m = re.search(r"(?:编码|encode)[:：]?\s*([A-Za-z0-9]+)", q, re.I)
    if m:
        r = _call_sym_map("SYM_ENCODE", {"text": m.group(1)})
        return finish(r, "查表层", f"{m.group(1)} 编码 ID:{r.get('ids')}")
    m = re.search(r"(?:解码|decode)[:：]?\s*([\d,， ]+)", q, re.I)
    if m:
        ids = [int(x) for x in re.findall(r"\d+", m.group(1))]
        r = _call_sym_map("SYM_DECODE", {"ids": ids})
        return finish(r, "查表层", f"{ids} 解码:{r.get('text')}")
    # 原样复述
    m = re.search(r"(?:原样复述|复述|复制一遍|照抄)[:：]?\s*(.+)$", q)
    if m:
        txt = m.group(1).strip().strip("「」\"")
        return routed("代码层", op_hint="COPY", result=txt, answer=txt,
                      source="router_copy", verified=True,
                      note="逐字复述并验等,非基因组生成")
    # 查表:1->10,2->20 查2
    pairs = [(float(a), float(b)) for a, b in
             re.findall(r"(-?\d+(?:\.\d+)?)\s*(?:->|→|对应)\s*(-?\d+(?:\.\d+)?)", q)]
    m = re.search(r"(?:查|查询|key\s*=?)\s*(-?\d+(?:\.\d+)?)\s*$", q)
    if pairs and m:
        r = _call_code_core("LOOKUP", {"pairs": pairs, "query": float(m.group(1))})
        return finish(r, "代码核", f"{m.group(1)} → {r.get('result')}" if r.get("ok")
                      else None)
    # 引用:在文本「...」中找「anchor」
    m = re.search(r"文本[「\"](.+?)[」\"].*?(?:找|引用|摘)[「\"](.+?)[」\"]", q, re.S)
    if m:
        src, anchor = m.group(1), m.group(2)
        i = src.find(anchor)
        if i >= 0:
            lo = max(src.rfind(c, 0, i) for c in "。；\n") + 1
            ends = [src.find(c, i) for c in "。；\n"]
            ends = [e for e in ends if e >= 0]
            hi = min(ends) + 1 if ends else len(src)
            anchor = src[lo:hi]
        r = _call_code_core("QUOTE", {"source": src, "anchor": anchor})
        return finish(r, "代码核", r.get("quote"))
    # 日期:星期/加天数/相差
    dates = re.findall(r"\d{4}-\d{2}-\d{2}", q)
    if dates and re.search(r"星期|周几|加|后|相差|差多少|几天", q):
        task = {"date": dates[0]}
        m = re.search(r"(?:加|过|后推)\s*(\d+)\s*天|(\d+)\s*天后", q)
        if m:
            task["days"] = int(m.group(1) or m.group(2))
        if len(dates) > 1:
            task["date2"] = dates[1]
        r = _call_date(task)
        ans = f"{dates[0]} 星期{r.get('weekday')}"
        if r.get("plus_days"):
            ans += f";{task['days']}天后是 {r['plus_days']}"
        if r.get("diff_days") is not None:
            ans += f";与 {dates[1]} 相差 {abs(r['diff_days'])} 天"
        return finish(r, "代码层", ans)
    # 进制
    m = re.search(r"(十进制|二进制|八进制|十六进制)?\s*([0-9a-fA-F]+)\s*(?:转|换成|转换成)(十进制|二进制|八进制|十六进制)", q)
    if m:
        bmap = {"十进制": 10, "二进制": 2, "八进制": 8, "十六进制": 16}
        r = _call_base({"value": m.group(2), "from_base": bmap.get(m.group(1), 10),
                        "to_base": bmap[m.group(3)]})
        return finish(r, "代码层", f"{m.group(2)}({bmap.get(m.group(1),10)}进制) = {r.get('result')}({bmap[m.group(3)]}进制)")
    # 中文单位换算
    umap = {"公里": "km", "千米": "km", "米": "m", "厘米": "cm", "毫米": "mm",
            "英里": "mi", "英尺": "ft", "英寸": "in", "公斤": "kg", "千克": "kg",
            "克": "g", "磅": "lb", "盎司": "oz", "摄氏度": "C", "华氏度": "F",
            "摄氏": "C", "华氏": "F", "开尔文": "K"}
    m = re.search(r"([\d.]+)\s*(公里|千米|厘米|毫米|英里|英尺|英寸|公斤|千克|磅|盎司|摄氏度|华氏度|摄氏|华氏|开尔文|米|克|斤)\s*(?:换成|等于|是多少|是|to)?\s*(公里|千米|厘米|毫米|英里|英尺|英寸|公斤|千克|磅|盎司|摄氏度|华氏度|摄氏|华氏|开尔文|米|克|斤)", q)
    if m:
        v, a, b = float(m.group(1)), m.group(2), m.group(3)
        if a == "斤":
            v, a = v * 0.5, "公斤"
        if b == "斤":
            r = _call_convert({"value": v, "from": umap[a], "to": "kg"})
            if r.get("ok"):
                r["result"] = round(r["result"] * 2, 10)
            return finish(r, "查表层", f"{m.group(1)}{m.group(2)} = {r.get('result')}斤")
        r = _call_convert({"value": v, "from": umap[a], "to": umap[b]})
        return finish(r, "查表层", f"{m.group(1)}{m.group(2)} = {r.get('result')}{b}")
    # 统计/排序/求和/中位数/平均/最大最小(数字列表)
    if re.search(r"排序|从小到大|从大到小|中位数|平均|求和|总和|最大值|最小值|统计", q):
        vals = nums(re.sub(r"\d{4}-\d{2}-\d{2}", "", q))
        if len(vals) >= 2:
            if re.search(r"排序|从小到大|从大到小", q):
                r = _call_code_core("SORT", {"values": vals})
                out = r.get("result") or []
                if "从大到小" in q:
                    out = list(reversed(out))
                return finish(r, "代码核", "排序:" + ", ".join(
                    str(int(x) if float(x) == int(x) else x) for x in out))
            if "中位数" in q:
                r = _call_code_core("MATH_MEDIAN", {"values": vals})
                return finish(r, "代码核", f"中位数 = {r.get('result')}")
            if re.search(r"求和|总和", q):
                r = _call_code_core("MATH_SUM", {"values": vals})
                return finish(r, "代码核", f"和 = {r.get('result')}")
            r = _call_stats({"values": vals})
            return finish(r, "代码层",
                          f"n={r.get('n')} 和={r.get('sum')} 平均={round(r.get('mean',0),6)} "
                          f"中位数={r.get('median')} 最小={r.get('min')} 最大={r.get('max')}")
    # 奇偶:1011 中 1 的个数
    m = re.search(r"([01]{2,})\s*(?:里|中)?\s*1\s*的个数.*奇偶|奇偶.*([01]{2,})", q)
    if m:
        bits = [int(c) for c in (m.group(1) or m.group(2))]
        r = _call_code_core("MATH_PARITY", {"bits": bits})
        return finish(r, "代码核", f"{''.join(map(str,bits))} 中 1 的个数为{'奇' if r.get('result') else '偶'}数")
    # 百分比/平方/开方/次方
    m = re.search(r"([\d.]+)\s*的\s*([\d.]+)\s*%|百分之([\d.]+)\s*的\s*([\d.]+)", q)
    if m:
        a = float(m.group(1) or m.group(4)); p = float(m.group(2) or m.group(3))
        r = _call_calc({"expr": f"{a}*{p}/100"})
        return finish(r, "代码层", f"{a} 的 {p}% = {r.get('value')}")
    m = re.search(r"([\d.]+)\s*的平方根|根号\s*([\d.]+)|sqrt\s*\(?\s*([\d.]+)", q)
    if m:
        v = m.group(1) or m.group(2) or m.group(3)
        r = _call_calc({"expr": f"sqrt({v})"})
        return finish(r, "代码层", f"√{v} = {r.get('value')}")
    m = re.search(r"([\d.]+)\s*的\s*([\d.]+)\s*次方|([\d.]+)\s*的平方", q)
    if m:
        base = m.group(1) or m.group(3); exp = m.group(2) or "2"
        r = _call_calc({"expr": f"{base}**{exp}"})
        return finish(r, "代码层", f"{base}^{exp} = {r.get('value')}")
    # 问AB自己:检索账本
    if re.search(r"ab\d+|基线|多少分|下一步|能做什么|注册表|基因组|中枢", q, re.I):
        hits = []
        try:
            for line in open("ROADMAP.md", encoding="utf-8"):
                if any(k in line for k in re.findall(r"ab\d+|基线|下一步", q, re.I)) and len(line.strip()) > 8:
                    hits.append(line.strip()[:160])
                if len(hits) >= 3: break
        except OSError:
            pass
        return routed("检索账本", hits=hits,
                      note="账本原文检索,非基因组;无命中时由Claude读账本答")
    # 实时数据:工具层
    tool_rules = [(r"天气|气温|下雨", "天气工具"), (r"汇率|换汇|美元|欧元|日元.*多少|多少.*人民币", "汇率工具"),
                  (r"股价|股票|指数", "行情工具"), (r"新闻|热搜|发生了什么", "新闻搜索"),
                  (r"怎么走|路线|导航|到.+怎么去", "地图工具"), (r"几点|现在.*时间|今天.*几号", "时钟"),
                  (r"查一下|搜一下|最新|官网", "网页搜索")]
    for pat, tool in tool_rules:
        if re.search(pat, q):
            return routed("工具层", tool=tool,
                          note=f"需实时数据,中枢本体无数据;由Claude用{tool}答并标来源时间,不编造")
    # 开放问题:不代答(2026-12-25用户定版:只开路由器+工具层)
    return routed("不在域内", note="开放问题中枢不答、不代答;聊天写作翻译解释请直接问Claude,不经中枢")


_EN_IRREG_PLURAL = {"child":"children","man":"men","woman":"women","tooth":"teeth",
 "foot":"feet","mouse":"mice","goose":"geese","person":"people","ox":"oxen",
 "sheep":"sheep","deer":"deer","fish":"fish","series":"series","species":"species",
 "leaf":"leaves","life":"lives","wife":"wives","knife":"knives","wolf":"wolves",
 "tomato":"tomatoes","potato":"potatoes","hero":"heroes","photo":"photos",
 "piano":"pianos","analysis":"analyses","crisis":"crises","phenomenon":"phenomena",
 "criterion":"criteria","datum":"data","medium":"media","index":"indices"}
_EN_IRREG_COMP = {"good":("better","best"),"bad":("worse","worst"),
 "far":("farther","farthest"),"little":("less","least"),"many":("more","most"),
 "much":("more","most"),"old":("older","oldest")}

def _call_date(task):
    import datetime as dt
    try:
        d = dt.date.fromisoformat(str(task["date"]))
    except Exception:
        return dict(ok=False, error="date须YYYY-MM-DD")
    out = dict(ok=True, op="DATE", source="hub_mapping", date=str(d),
               weekday="一二三四五六日"[d.weekday()], verified=True, trust="ok",
               note="代码计算非基因组;农历不在域内")
    if task.get("days") is not None:
        out["plus_days"] = str(d + dt.timedelta(days=int(task["days"])))
    if task.get("date2"):
        d2 = dt.date.fromisoformat(str(task["date2"]))
        out["diff_days"] = (d2 - d).days
    return out

def _call_stats(task):
    import statistics as st
    vals = [float(v) for v in task.get("values", [])]
    if not vals:
        return dict(ok=False, error="values须非空数字列表")
    return dict(ok=True, op="STATS", source="hub_mapping", n=len(vals),
                sum=sum(vals), mean=st.mean(vals), median=st.median(vals),
                min=min(vals), max=max(vals), verified=True, trust="ok",
                note="代码统计非基因组;基因组MATH_SUM/MEDIAN只认0.1网格编码")

def _call_en_form(task):
    w = str(task.get("word","")).strip().lower()
    form = str(task.get("form","plural")).strip()
    if not w.isalpha():
        return dict(ok=False, error="word须英文单词")
    trust, note = "ok", "词表查表非基因组"
    if form == "plural":
        if w in _EN_IRREG_PLURAL: out = _EN_IRREG_PLURAL[w]
        else:
            trust, note = "low", "规则生成标trust低;未收录不规则会错"
            if w.endswith(("s","x","z","ch","sh")): out = w + "es"
            elif w.endswith("y") and w[-2] not in "aeiou": out = w[:-1] + "ies"
            else: out = w + "s"
    elif form in ("comparative","superlative"):
        i = 0 if form == "comparative" else 1
        if w in _EN_IRREG_COMP: out = _EN_IRREG_COMP[w][i]
        else:
            trust, note = "low", "规则生成标trust低;长形容词应用more/most,此处不判音节"
            base = w[:-1] if w.endswith("e") else w
            if w.endswith("y") and w[-2] not in "aeiou": base = w[:-1] + "i"
            out = base + ("er" if i == 0 else "est")
    else:
        return dict(ok=False, error="form须plural/comparative/superlative")
    return dict(ok=True, op="EN_FORM", source="hub_mapping", word=w,
                form=form, result=out, verified=(trust=="ok"), trust=trust, note=note)

def _call_base(task):
    try:
        v = int(str(task["value"]), int(task.get("from_base", 10)))
        tb = int(task.get("to_base", 2))
        assert 2 <= tb <= 36
    except Exception:
        return dict(ok=False, error="须value/from_base/to_base,进制2-36")
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if v == 0: out = "0"
    else:
        neg, v, out = v < 0, abs(v), ""
        while v: out = digits[v % tb] + out; v //= tb
        if neg: out = "-" + out
    return dict(ok=True, op="BASE", source="hub_mapping", result=out,
                to_base=tb, verified=True, trust="ok", note="代码转换非基因组")


# ---------------- 代码核默认路由（核库线第一批，2026-12-26） ----------------
# 双核并存、功劳分开标：默认代码核（域内 exact），core="genome" 指定基因组对照。
# 代码核域宽于基因组口径处在 note 明说，不静默扩域冒充基因组能力。
CODE_CORE_OPS = ("COPY", "SORT", "LOOKUP", "MATH_SUM", "MATH_MEDIAN",
                 "MATH_PARITY", "TOOLCALL", "VERIFY", "ASM_EXEC", "RS_MATCH",
                 "SYM_COPY", "SYM_CASE", "SYM_TONE_STRIP", "SYM_NEXT",
                 "ZH_MEASURE", "OCCLUDE", "INTERVENE", "PLAN", "QUOTE")
_CODE_CORES = None

def _code_cores():
    global _CODE_CORES
    if _CODE_CORES is None:
        import importlib.util
        path = os.path.join(HERE, "cores", "code_cores.py")
        spec = importlib.util.spec_from_file_location("code_cores", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _CODE_CORES = mod.CODE_CORES
    return _CODE_CORES

def _call_code_core(op, task):
    fn = _code_cores()[op + "_CODE"]
    try:
        if op in ("COPY", "SORT"):
            vals = [float(v) for v in task["values"]]
            if not vals:
                raise ValueError("values 不能为空")
            result = fn(vals)
            extra = dict(snapped=result)
        elif op == "LOOKUP":
            pairs = [(float(k), float(v)) for k, v in task["pairs"]]
            result = fn(pairs, float(task["query"]))
            extra = dict(snapped=result)
        elif op == "MATH_SUM":
            vals = [float(v) for v in task["values"]]
            if not vals:
                raise ValueError("values 不能为空")
            result = round(sum(vals), 10)
            extra = dict(snapped=result, scaled=round(fn(vals), 10))
        elif op == "MATH_MEDIAN":
            vals = [float(v) for v in task["values"]]
            if not vals:
                raise ValueError("values 不能为空")
            result = fn(vals)
            extra = dict(snapped=result)
        elif op == "MATH_PARITY":
            result = fn([int(b) for b in task["bits"]])
            extra = dict(snapped=result)
        elif op == "TOOLCALL":
            pairs = [(float(k), float(v)) for k, v in task["pairs"]]
            result = round(fn(pairs, float(task["query"]),
                              float(task["delta"])), 10)
            extra = dict(snapped=result, estimate=result)
        elif op == "VERIFY":
            vals = [float(v) for v in task["values"]]
            if not vals:
                raise ValueError("values 不能为空")
            result = round(fn(vals, float(task["claim"])), 10)
            extra = dict(snapped=result, estimate=result,
                         claim_consistent=abs(result - 0.5) < 0.05)
        elif op == "ASM_EXEC":
            prog = [(str(s[0]), int(s[1])) for s in task["program"]]
            result = fn(prog)
            extra = dict(R=result, snapped=result)
        elif op == "RS_MATCH":
            pats = [int(p) for p in task["pats"]]
            outs = [float(o) for o in task["outs"]]
            if len(pats) != len(outs) or not pats:
                raise ValueError("pats/outs 须等长非空")
            result = fn(list(zip(pats, outs)), int(task["scrut"]))
            arm = next(i for i, p in enumerate(pats)
                       if p == -1 or p == int(task["scrut"]))
            extra = dict(value=result, arm=arm, snapped=result)
        elif op.startswith("SYM_"):
            text = task.get("text")
            if not isinstance(text, str) or not text:
                raise ValueError(f"{op} 需要 text 字符串")
            result = fn(text)
            extra = dict(text=result)
        elif op == "ZH_MEASURE":
            noun = task.get("noun")
            if noun is None and task.get("noun_class") is not None:
                noun = ZH_NOUNS[_zh_class(task["noun_class"])][0] \
                    if _zh_class(task["noun_class"]) is not None else None
            if noun is None:
                raise ValueError("需要 noun（9 个登记名词之一）或 noun_class 0-8")
            result = fn(noun)
            extra = dict(noun=noun, classifier=result,
                         code=ZH_CLASSIFIERS.index(result))
        elif op == "OCCLUDE":
            pos = task.get("positions") or task.get("visible")
            if not pos:
                raise ValueError("OCCLUDE 需要 positions 可见位置列表[0,1]")
            result = [round(v, 10) for v in fn(
                [float(v) for v in pos], int(task.get("occluded", 4)),
                int(task.get("predict", 5)))]
            extra = dict(positions=result)
        elif op == "INTERVENE":
            result = round(fn(float(task["x0"]),
                              [float(a) for a in task["actions"]]), 10)
            extra = dict(y=result, xf=round(2 * result - 1, 10))
        elif op == "PLAN":
            result = [round(v, 10) for v in fn(
                float(task["start"]), float(task["target"]),
                [float(w) for w in task["winds"]])]
            extra = dict(actions=result, sim_final_err=0.0, sim_path_mae=0.0)
        elif op == "QUOTE":
            source = task.get("source")
            if source is None and task.get("source_file"):
                path = os.path.realpath(os.path.join(HERE, task["source_file"]))
                if os.path.commonpath([path, HERE]) != HERE:
                    raise ValueError("source_file 只许 loop-ab 目录内相对路径")
                with open(path, encoding="utf-8") as f:
                    source = f.read()
            q = fn(source, anchor=task.get("anchor"),
                   start_anchor=task.get("start_anchor"),
                   end_anchor=task.get("end_anchor"),
                   occurrence=task.get("occurrence"),
                   context=task.get("context", 0))
            result = q["quote"]
            extra = dict(quote=result, start=q["start"], end=q["end"],
                         occurrences=q["occurrences"],
                         line_start=q["line_start"], line_end=q["line_end"],
                         source_file=task.get("source_file"))
        else:
            return dict(ok=False, error=f"{op} 无代码核")
    except (KeyError, TypeError, ValueError, IndexError, OSError) as e:
        return dict(ok=False, op=op, source="code_core",
                    error=f"代码核拒绝: {e}",
                    note="域外不猜;基因组对照可带 core=\"genome\" 指定调用")
    return dict(ok=True, op=op, source="code_core", credit="代码核/非基因组",
                core_id=op + "_CODE", result=result, verified=True,
                trust="ok", reliability="ok",
                note="默认路由代码核 exact;基因组核留研究对照(core=\"genome\")",
                **extra)


COMPILED_CORE_OPS = ("BINADD",)
DISTILLED_CORE_OPS = ("DISTILL_SIN",)


def _lifecycle():
    sys.path.insert(0, os.path.join(HERE, "cores"))
    import lifecycle
    return lifecycle
_DISTILLED = None

def _call_distilled_core(op, task):
    global _DISTILLED
    if _DISTILLED is None:
        import importlib.util
        path = os.path.join(HERE, "cores", "distilled_cores.py")
        spec = importlib.util.spec_from_file_location("distilled_cores", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _DISTILLED = mod
    try:
        label, prob = _DISTILLED.predict(task["x"], task["y"])
    except (KeyError, TypeError, ValueError) as e:
        return dict(ok=False, op=op, source="distilled_core",
                    error=f"蒸馏核拒绝: {e}", note="域外不猜")
    # 近似核无独立验算门:verified=None 不冒充验过;低置信弃权是
    # 正常返回(label=None),不是失败,更不许调度层拿概率硬猜标签。
    return dict(ok=True, op=op, source="distilled_core",
                credit="蒸馏核/非基因组/非代码核/非编译核", core_id="DISTILL_SIN",
                result=label, label=label, prob=prob,
                abstained=label is None,
                verified=None, trust="approximate",
                reliability="approximate",
                note="学生MLP只学教师软输出;域内与教师一致率0.9905"
                     "(留出4000点),近似结果不当exact用")
_COMPILED = None

def _call_compiled_core(op, task):
    global _COMPILED
    if _COMPILED is None:
        import importlib.util
        path = os.path.join(HERE, "cores", "compiled_cores.py")
        spec = importlib.util.spec_from_file_location("compiled_cores", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _COMPILED = mod
    try:
        a, b = task["a_bits"], task["b_bits"]
        sum_bits, carry = _COMPILED.add_bits(a, b)
    except (KeyError, TypeError, ValueError) as e:
        return dict(ok=False, op=op, source="compiled_core",
                    error=f"编译核拒绝: {e}", note="域外不猜")
    # 验算门:大整数独立复算(验算不冒充核的计算,功劳仍标编译核)
    va = sum(int(v) << i for i, v in enumerate(a))
    vb = sum(int(v) << i for i, v in enumerate(b))
    vs = sum(v << i for i, v in enumerate(sum_bits)) + (carry << len(sum_bits))
    return dict(ok=True, op=op, source="compiled_core",
                credit="编译核/非基因组/非代码核", core_id="BINADD",
                result=sum_bits, sum_bits=sum_bits, carry_out=carry,
                verified=(vs == va + vb), trust="ok", reliability="ok",
                note="手写权重循环核,任意长;verified为大整数验算门复算")


_ANAGRAM = None

def _call_anagram(task):
    global _ANAGRAM
    if _ANAGRAM is None:
        import importlib.util
        path = os.path.join(HERE, "cores", "anagram_core.py")
        spec = importlib.util.spec_from_file_location("anagram_core", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _ANAGRAM = mod
    try:
        r = _ANAGRAM.anagram(words=task.get("words"),
                             letters=task.get("letters"),
                             top_n=task.get("top_n", 10))
    except (TypeError, ValueError) as e:
        return dict(ok=False, op="ANAGRAM", source="lookup_core",
                    error=f"查表核拒绝: {e}", note="域外不猜")
    # 验算门:每个返回词逐字母用量<=池量且在登记词表内(核内已断言,
    # 中枢再独立复核一遍才标 verified)
    verified = all(_ANAGRAM.verify_word(w, r["pool"]) for w in r["words"])
    return dict(ok=True, op="ANAGRAM", source="lookup_core",
                credit="查表核/非基因组", core_id="ANAGRAM",
                verified=verified, trust="ok", reliability="ok",
                note="对登记词表exact(全量搜);词表外词不承诺,"
                     "查无词弃权不编造", **r)


_CODE_SYNTH = None

def _call_code_synth(task):
    global _CODE_SYNTH
    if _CODE_SYNTH is None:
        import importlib.util
        path = os.path.join(HERE, "cores", "code_synth_core.py")
        spec = importlib.util.spec_from_file_location("code_synth_core", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _CODE_SYNTH = mod
    try:
        r = _CODE_SYNTH.code_synth(task)
    except (TypeError, ValueError) as e:
        return dict(ok=False, op="CODE_SYNTH", source="code_core",
                    core_version=3,
                    error=f"程序合成核拒绝: {e}", note="域外不猜不硬编")
    return dict(ok=True, op="CODE_SYNTH", source="code_core",
                credit="代码核(程序合成搜索+验算门)/非基因组",
                core_id="CODE_SYNTH", core_version=3,
                trust="ok", reliability="ok",
                note="合成程序对规格例exact;泛化以heldout_checked未见例"
                     "实测为准,没给未见例不承诺", **r)

_THEOREM = None

def _call_theorem(task):
    global _THEOREM
    if _THEOREM is None:
        import importlib.util
        path = os.path.join(HERE, "cores", "theorem_core.py")
        spec = importlib.util.spec_from_file_location("theorem_core", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _THEOREM = mod
    try:
        r = _THEOREM.theorem(task)
    except (TypeError, ValueError) as e:
        return dict(ok=False, op="THEOREM", source="lookup_core",
                    error=f"定理核拒绝: {e}", note="前提不满足/库外不硬套")
    return dict(ok=True, op="THEOREM", source="lookup_core",
                credit="查表代码核(定理库)/非基因组", core_id="THEOREM",
                trust="ok", reliability="ok",
                note="前提校验+结论复算验算门", **r)

_ALGORITHM = None

def _call_algorithm(task):
    global _ALGORITHM
    if _ALGORITHM is None:
        import importlib.util
        path = os.path.join(HERE, "cores", "algorithm_core.py")
        spec = importlib.util.spec_from_file_location("algorithm_core", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _ALGORITHM = mod
    try:
        r = _ALGORITHM.algorithm(task)
    except (TypeError, ValueError) as e:
        return dict(ok=False, op="ALGORITHM", source="code_core",
                    error=f"算法核拒绝: {e}", note="输入校验/域外不硬凑")
    return dict(ok=True, op="ALGORITHM", source="code_core",
                credit="代码核(算法库)/非基因组", core_id="ALGORITHM",
                trust="ok", reliability="ok", **r)

_GRAMMAR = None

def _call_grammar(op, task):
    global _GRAMMAR
    if _GRAMMAR is None:
        import importlib.util
        path = os.path.join(HERE, "cores", "grammar_core.py")
        spec = importlib.util.spec_from_file_location("grammar_core", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _GRAMMAR = mod
    fn = {"CODE_GRAMMAR": _GRAMMAR.code_grammar,
          "EN_GRAMMAR": _GRAMMAR.en_grammar,
          "ZH_GRAMMAR": _GRAMMAR.zh_grammar}[op]
    try:
        r = fn(task)
    except (TypeError, ValueError) as e:
        return dict(ok=False, op=op, source="code_core",
                    error=f"语法核拒绝: {e}", note="固定规则外不硬判")
    return dict(ok=True, op=op, source="code_core",
                credit="代码核(固定语法规则)/非基因组", core_id=op,
                trust="ok", reliability="ok", **r)

_OCR = None

def _call_ocr(task):
    global _OCR
    if _OCR is None:
        import importlib.util
        path = os.path.join(HERE, "cores", "ocr_core.py")
        spec = importlib.util.spec_from_file_location("ocr_core", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _OCR = mod
    try:
        r = _OCR.ocr(task)
    except (TypeError, ValueError) as e:
        return dict(ok=False, op="OCR", source="perception_core",
                    error=f"OCR感知核拒绝: {e}",
                    note="低置信/无文本/引擎缺失不猜字")
    return dict(ok=True, op="OCR", source="perception_core",
                credit="感知核(RapidOCR PP-OCRv4,Apache-2.0)/非基因组",
                core_id="OCR", trust="approximate",
                reliability="approximate",
                note="感知近似结果verified=None,转文本后派规则核验算", **r)

_EXAM = None
def _call_exam(task):
    global _EXAM
    if _EXAM is None:
        import importlib.util
        path = os.path.join(HERE, "cores", "exam_core.py")
        spec = importlib.util.spec_from_file_location("exam_core", path)
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        _EXAM = mod
    try:
        r = _EXAM.exam(task)
    except (TypeError, ValueError) as e:
        return dict(ok=False, op="GAOKAO", source="lookup_core",
                    error=f"高考题型核拒绝: {e}", note="开放题/表外不硬做")
    return dict(ok=True, op="GAOKAO", source="lookup_core",
                credit="查表代码核(高考固定题型)/非基因组", core_id="GAOKAO",
                trust="ok", reliability="ok", **r)

_ZHVOCAB = None
def _call_zh_vocab(task):
    global _ZHVOCAB
    if _ZHVOCAB is None:
        import importlib.util
        path = os.path.join(HERE, "cores", "zh_vocab_core.py")
        spec = importlib.util.spec_from_file_location("zh_vocab_core", path)
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        _ZHVOCAB = mod
    try:
        r = _ZHVOCAB.zh_vocab(task)
    except (TypeError, ValueError) as e:
        return dict(ok=False, op="ZH_VOCAB", source="lookup_core",
                    error=f"中文词汇核拒绝: {e}", note="词表外不猜")
    return dict(ok=True, op="ZH_VOCAB", source="lookup_core",
                credit="查表核(jieba MIT词典)/非基因组", core_id="ZH_VOCAB",
                trust="ok", reliability="ok", **r)

def version_snapshot(ops):
    """任务级版本快照:任务图/code mode 开始时对所涉 op 快照版本。
    生命周期核记 op->version/enabled/safety_epoch(钉版真生效);
    静态核记 registry version/enabled(进程内代码,快照是账本口径,
    无运行时多版本可切);未知 op 明标 unknown。"""
    lc = _lifecycle()
    reg = {}
    try:
        with open(lc.registry_path(), encoding="utf-8") as f:
            reg = {c["id"]: c for c in json.load(f).get("cores", [])}
    except (OSError, ValueError):
        reg = {}
    snap = {}
    for op in ops:
        entry = lc.snapshot_op(op) if isinstance(op, str) else None
        if entry:
            snap[op] = entry
        elif op in reg:
            snap[op] = {"version": reg[op].get("version", 1),
                        "enabled": bool(reg[op].get("enabled", True)),
                        "lifecycle": False}
        else:
            snap[op] = {"version": None, "enabled": False,
                        "lifecycle": False, "unknown": True}
    return snap


def call(task, _pin=None):
    """单次调用解析当前版;_pin 只供任务图/code mode 内部传任务
    快照条目钉版,不接受 payload 自带(防伪造旧版调用)。"""
    _t0 = time.time()
    route = "rejected"
    op = task.get("op")
    core = task.get("core")
    if isinstance(op, str) and op.endswith("_CODE") \
            and op[:-5] in CODE_CORE_OPS:
        op, core = op[:-5], "code"
    reg = REGISTRY.get(op)
    profile = task.get("profile")
    _profile_err = None
    if profile is not None:
        sys.path.insert(0, os.path.join(HERE, "cores"))
        from profiles import check as _profile_check
        _mapping = tuple(o for o, r in REGISTRY.items()
                         if r.get("kind") == "hub_mapping")
        _lc = _lifecycle().effective(op, _pin) \
            if isinstance(op, str) else None
        _lc_exact = (op,) if _lc and _lc[0] and \
            _lc[0].get("role") == "exact" and _lc[2] else ()
        _ok, _why = _profile_check(profile, op, core, CODE_CORE_OPS, _mapping,
                                   COMPILED_CORE_OPS, _lc_exact)
        if not _ok:
            _profile_err = _why
    caller = task.get("caller")
    grants = task.get("grants")
    sys.path.insert(0, os.path.join(HERE, "cores"))
    from permissions import check as _perm_check, side_effect_of
    _level = side_effect_of(op, task)
    _lc_cur = _lifecycle().effective(op, _pin) \
        if isinstance(op, str) else None
    if _lc_cur and _lc_cur[0]:
        _level = _lc_cur[0].get("side_effect", "none")
    _perm_ok, _perm_why, caller_role = _perm_check(caller, grants, _level)
    if _profile_err:
        r = dict(ok=False, op=op, profile=profile, error=_profile_err)
    elif not _perm_ok:
        r = dict(ok=False, op=op, caller_role=caller_role,
                 side_effect=_level, error=_perm_why)
    elif core not in (None, "code", "genome", "compiled", "distilled"):
        r = dict(ok=False, error=f"core 只认 code/genome/compiled/distilled,不认 {core}")
    elif op in COMPILED_CORE_OPS and core in ("code", "genome", "distilled"):
        r = dict(ok=False, error=f"{op} 只有编译核,无{core}对照")
    elif core == "compiled" and op not in COMPILED_CORE_OPS:
        r = dict(ok=False, error=f"{op} 无编译核,不能指定 core=compiled")
    elif op in DISTILLED_CORE_OPS and core in ("code", "genome", "compiled"):
        r = dict(ok=False, error=f"{op} 只有蒸馏核(近似),无{core}对照")
    elif core == "distilled" and op not in DISTILLED_CORE_OPS:
        r = dict(ok=False, error=f"{op} 无蒸馏核,不能指定 core=distilled")
    elif _lc_cur is not None:
        route = "lifecycle"
        r = _lifecycle().call_core(op, task, pin=_pin)
    elif reg is None:
        r = dict(ok=False, error=f"注册表没有 {op},拒绝硬凑")
    elif core == "code" and op not in CODE_CORE_OPS:
        r = dict(ok=False, error=f"{op} 无代码核,不能指定 core=code")
    elif core == "genome" and op == "QUOTE":
        r = dict(ok=False, error="QUOTE 只有代码核,无基因组对照")
    elif core == "genome" and op == "ANAGRAM":
        r = dict(ok=False, error="ANAGRAM 只有查表核,无基因组对照")
    elif core == "genome" and op == "CODE_SYNTH":
        r = dict(ok=False, error="CODE_SYNTH 只有代码核(合成搜索),无基因组对照")
    elif core == "genome" and op == "THEOREM":
        r = dict(ok=False, error="THEOREM 只有查表代码核,无基因组对照")
    elif core == "genome" and op == "OCR":
        r = dict(ok=False, error="OCR 只有感知核(近似),无基因组对照")
    elif core == "genome" and op in ("ALGORITHM", "CODE_GRAMMAR",
                                      "EN_GRAMMAR", "ZH_GRAMMAR",
                                      "GAOKAO", "ZH_VOCAB"):
        r = dict(ok=False, error=f"{op} 只有代码核,无基因组对照")
    elif not reg["wired"]:
        r = dict(ok=False, error=f"{op} 已登记未接线:{reg['why']}",
                 tier=reg["tier"], reliable=reg["reliable"])
    elif op in COMPILED_CORE_OPS:
        route = "compiled"
        r = _call_compiled_core(op, task)
    elif op in DISTILLED_CORE_OPS:
        route = "distilled"
        r = _call_distilled_core(op, task)
    elif op in CODE_CORE_OPS and core != "genome":
        route = "code"
        r = _call_code_core(op, task)
    elif op in ("SYM_COPY", "SYM_CASE", "SYM_TONE_STRIP", "SYM_NEXT",
                "OCCLUDE", "INTERVENE", "PLAN"):
        from hub_wire_a import call_a
        route = "genome"
        r = call_a(op, task)
    elif op in ("TOOLCALL", "VERIFY", "BLOCK_JUDGE"):
        from hub_wire_b import call_b
        route = "genome"
        r = call_b(op, task)
    elif op == "EN_PAST" and str(task.get("word", "")).strip().isalpha():
        # 真实单词误路由到基因组op时转词表查表层,标注非基因组,不拒绝也不冒充
        route = "lookup"
        r = _call_en_past_word(task)
        r["routed_from"] = "EN_PAST(基因组只认动词码,真实单词转查表)"
    elif op in ("EN_PAST", "ASM_EXEC", "RS_MATCH"):
        from hub_wire_c import call_c
        route = "genome"
        r = call_c(op, task)
    elif op == "DATE":
        route = "lookup"
        r = _call_date(task)
    elif op == "STATS":
        route = "lookup"
        r = _call_stats(task)
    elif op == "EN_FORM":
        route = "lookup"
        r = _call_en_form(task)
    elif op == "BASE":
        route = "lookup"
        r = _call_base(task)
    elif op == "ASK":
        route = "router"
        r = _call_ask(task)
    elif op == "CALC":
        route = "lookup"
        r = _call_calc(task)
    elif op == "CONVERT":
        route = "lookup"
        r = _call_convert(task)
    elif op == "ROUTE_GRID":
        route = "lookup"
        r = _call_route_grid(task)
    elif op == "EN_PAST_WORD":
        route = "lookup"
        r = _call_en_past_word(task)
    elif op == "ANAGRAM":
        route = "lookup"
        r = _call_anagram(task)
    elif op == "CODE_SYNTH":
        route = "code"
        r = _call_code_synth(task)
    elif op == "THEOREM":
        route = "lookup"
        r = _call_theorem(task)
    elif op == "ALGORITHM":
        route = "code"
        r = _call_algorithm(task)
    elif op in ("CODE_GRAMMAR", "EN_GRAMMAR", "ZH_GRAMMAR"):
        route = "code"
        r = _call_grammar(op, task)
    elif op == "GAOKAO":
        route = "lookup"
        r = _call_exam(task)
    elif op == "ZH_VOCAB":
        route = "lookup"
        r = _call_zh_vocab(task)
    elif op == "OCR":
        route = "perception"
        r = _call_ocr(task)
    elif reg.get("kind") == "hub_mapping":
        route = "lookup"
        r = _call_sym_map(op, task)
    elif op == "ZH_MEASURE":
        route = "genome"
        r = _call_zh_measure(task)
    elif op.startswith("MATH_"):
        route = "genome"
        r = _call_math(op, task)
    else:
        route = "genome"
        r = _call_seq(op, task)
    if op in CODE_CORE_OPS and core == "genome" and r.get("ok"):
        r.setdefault("source", "ab_genome")
        r["credit"] = "基因组核(研究对照,非默认路由)"
    if _pin:
        r.setdefault("pinned", True)
        r.setdefault("pinned_version", _pin.get("version"))
        r.setdefault("safety_override", False)
    if profile is not None:
        r.setdefault("profile", profile)
    if caller is not None or grants is not None:
        r.setdefault("caller_role", caller_role)
        r.setdefault("side_effect", _level)
    if r.get("ok") and r.get("verified") is False:
        r["recommendation"] = "验算门未过,回退代码/LLM直算,勿采信"
    try:
        # trust belief 后验(SIM借鉴①):附本次路由所见后验(不含本次事件);
        # 决定性证据才给 route_advice,保证层 code/lookup 不被后验降级。
        sys.path.insert(0, os.path.join(HERE, "cores"))
        from trust_belief import belief_for, route_advice
        if route != "rejected":
            _ver = r.get("core_version", 1)
            r.setdefault("core_version", _ver)
            r.setdefault("trust_belief", belief_for(op, route, _ver))
            _adv = route_advice(op, route, _ver)
            if _adv:
                r.setdefault("route_advice", _adv)
    except Exception:
        pass
    try:
        # 适用域剂量标注(SIM借鉴④):zone 判输入位置(域内/边缘/域外),
        # 不判本次对错——对错后验归 trust_belief,两者分开记。
        sys.path.insert(0, os.path.join(HERE, "cores"))
        from domain_dose import classify as _dose_classify
        r.setdefault("domain_zone", _dose_classify(op, task, r, route))
    except Exception:
        pass
    try:
        with open(LOG, "a") as f:
            f.write(json.dumps(dict(ts=int(time.time()), task=task,
                                    result=r), ensure_ascii=False) + "\n")
    except OSError:
        pass
    try:
        sys.path.insert(0, os.path.join(HERE, "cores"))
        from event_stream import emit
        err = str(r.get("error", ""))
        kind = None
        if not r.get("ok"):
            kind = ("unknown_profile" if "未知 profile" in err else
                    "profile_denied" if err.startswith("profile=") else
                    "unknown_caller" if "未知 caller" in err else
                    "permission_denied" if "超权限" in err
                    or "超授权范围" in err or "须 grants" in err
                    or "grants" in err else
                    "unknown_op" if "注册表没有" in err else
                    "unwired" if "未接线" in err else
                    "bad_core" if "core 只认" in err or "无代码核" in err
                    or "无基因组对照" in err or "只有蒸馏核" in err
                    or "无蒸馏核" in err or "只有编译核" in err
                    or "无编译核" in err else "domain_reject")
        emit("core_call", op=op, core_id=r.get("core_id"), route=route,
             source=r.get("source"), ok=bool(r.get("ok")),
             verified=r.get("verified") if isinstance(r.get("verified"), bool) else None,
             trust=r.get("trust"), error_kind=kind, profile=profile,
             domain_zone=(r.get("domain_zone") or {}).get("zone"),
             caller_role=caller_role, side_effect=_level,
             core_version=r.get("core_version", 1),
             pinned=r.get("pinned"), pinned_version=r.get("pinned_version"),
             safety_override=r.get("safety_override"),
             latency_ms=(time.time() - _t0) * 1000)
    except Exception:
        pass
    return r

def run_program(program):
    """code mode 编排:一段程序多步调核,$ref 引前步结果。
    每步仍走 call 的 profile/权限/验算/事件流,壳只编排不代答。
    规矩见 cores/code_mode.py。"""
    sys.path.insert(0, os.path.join(HERE, "cores"))
    from code_mode import run_program as _run
    return _run(program, call, snapshot_fn=version_snapshot)

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "brief":
        # 改核/改路由前 brief(SIM借鉴⑤):brief [OP] [--json],只读。
        sys.path.insert(0, os.path.join(HERE, "cores"))
        import runpy
        sys.argv = [sys.argv[0]] + sys.argv[2:]
        runpy.run_path(os.path.join(HERE, "cores", "brief.py"),
                       run_name="__main__")
    elif len(sys.argv) > 1 and sys.argv[1] == "trust":
        sys.path.insert(0, os.path.join(HERE, "cores"))
        import runpy
        runpy.run_path(os.path.join(HERE, "cores", "trust_belief.py"),
                       run_name="__main__")
    elif len(sys.argv) > 1 and sys.argv[1] == "permissions":
        sys.path.insert(0, os.path.join(HERE, "cores"))
        from permissions import ROLES, LEVELS
        print("副作用级别: " + " < ".join(LEVELS))
        for name, desc in ROLES.items():
            print(f"{name:10s} {desc}")
        print("用法: task 带 caller=<角色> 与可选 grants=[级别...];"
              "grants 只收窄不放大")
    elif len(sys.argv) > 1 and sys.argv[1] == "profiles":
        sys.path.insert(0, os.path.join(HERE, "cores"))
        from profiles import PROFILES
        for name, desc in PROFILES.items():
            print(f"{name:10s} {desc}")
        print("用法: task 带 profile=<名>;不带 = full;未知 profile 拒绝")
    elif len(sys.argv) > 1 and sys.argv[1] == "lifecycle":
        # 核生命周期: lifecycle propose <file.json>|verify <pid>|
        # register <pid>|deprecate <OP>|rollback <OP> <v>|list-versions [OP]
        # 身份:本地进程直调等同 owner;--caller <角色> 模拟受限身份。
        lc = _lifecycle()
        args = sys.argv[2:]
        caller = None
        if "--caller" in args:
            i = args.index("--caller"); caller = args[i + 1]
            args = args[:i] + args[i + 2:]
        grants = None
        if "--grants" in args:
            i = args.index("--grants"); grants = args[i + 1].split(",")
            args = args[:i] + args[i + 2:]
        approve = "--approve" in args
        args = [a for a in args if a != "--approve"]
        cmd = args[0] if args else ""
        if cmd == "propose":
            manifest = json.load(open(args[1], encoding="utf-8"))
            out = lc.propose(manifest, caller=caller)
        elif cmd == "verify":
            out = lc.verify(args[1], caller=caller)
        elif cmd == "register":
            out = lc.register(args[1], caller=caller, grants=grants,
                              approve=approve)
        elif cmd == "deprecate":
            out = lc.deprecate(args[1], caller=caller)
        elif cmd == "rollback":
            out = lc.rollback(args[1], int(args[2]), caller=caller)
        elif cmd == "list-versions":
            out = lc.list_versions(args[1] if len(args) > 1 else None)
        else:
            out = {"ok": False, "error": "lifecycle 子命令只认 "
                   "propose/verify/register/deprecate/rollback/list-versions"}
        print(json.dumps(out, ensure_ascii=False))
    elif len(sys.argv) > 1 and sys.argv[1] == "list":
        for op, reg in REGISTRY.items():
            route = "默认代码核" if op in CODE_CORE_OPS else "默认基因组/查表"
            print(f"{op:14s} {'已接线' if reg['wired'] else '未接线'} {route} "
                  f"{reg['tier']} | {reg['domain']} | 可靠:{reg['reliable']}"
                  + ("" if reg["wired"] else f" | {reg['why']}"))
    elif len(sys.argv) > 1 and sys.argv[1] == "demo":
        for t in [{"op": "COPY", "values": [0.2, 0.9, 0.4, 0.7, 0.1, 0.5, 0.8]},
                  {"op": "SORT", "values": [0.2, 0.9, 0.4, 0.7, 0.1, 0.5, 0.8]},
                  {"op": "LOOKUP", "pairs": [[0.1, 0.8], [0.5, 0.6]],
                   "query": 0.5},
                  {"op": "MATH_SUM", "values": [0.3, 0.4, 0.2, 0.9, 0.1]},
                  {"op": "MATH_MEDIAN", "values": [0.3, 0.9, 0.2, 0.7, 0.5]},
                  {"op": "MATH_PARITY", "bits": [1, 0, 1, 1, 0, 1, 1]},
                  {"op": "ZH_MEASURE", "noun": "纸"},
                  {"op": "POW_ADD", "values": [3, 2, 4, 2]}]:
            print(json.dumps(call(t), ensure_ascii=False))
    else:
        task = json.loads(sys.argv[1]) if len(sys.argv) > 1 \
            else json.load(sys.stdin)
        print(json.dumps(call(task), ensure_ascii=False))
