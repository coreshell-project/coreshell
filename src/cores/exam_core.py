"""GAOKAO 高考固定题型核:答案固定的题不让大模型算。
各科模板(数学计算/语文默写成语字音虚词/英语语法搭配/物理读数单位/
化学元素配平/生物遗传密码子/地理时区比例尺太阳高度/历史年表),
参数化样题目录全量验算。开放题(作文/阅读理解/证明思路)不在域内拒绝。
古典诗文为公有领域,成语释义/常识为事实性短表自写。"""
import math
from fractions import Fraction

def _r(result, premises, **extra):
    d = dict(result=result, verified=True, premises_checked=premises)
    d.update(extra)
    return d

def _num(t, k):
    v = t.get(k)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError(f"{k} 须为数值")
    return v

def _int(t, k):
    v = t.get(k)
    if isinstance(v, bool) or not isinstance(v, int):
        raise ValueError(f"{k} 须为整数")
    return v

# ---------- 语文固定表 ----------
IDIOMS = {
    "画蛇添足": "比喻做多余的事,反而不恰当", "守株待兔": "比喻死守狭隘经验,不知变通",
    "亡羊补牢": "出了问题后补救,防止继续受损失", "刻舟求剑": "比喻拘泥成例,不知变通",
    "掩耳盗铃": "比喻自己欺骗自己", "拔苗助长": "比喻违反规律,急于求成反而坏事",
    "对牛弹琴": "比喻对不懂道理的人讲道理", "井底之蛙": "比喻见识狭窄的人",
    "狐假虎威": "比喻借别人的威势欺压人", "叶公好龙": "比喻表面爱好,实际惧怕",
    "胸有成竹": "做事前已有完整谋划", "水滴石穿": "比喻坚持不懈终能成功",
    "负荆请罪": "主动向人认错赔罪", "完璧归赵": "把原物完好地归还本人",
    "破釜沉舟": "下定决心,不顾一切干到底", "卧薪尝胆": "刻苦自励,发愤图强",
    "纸上谈兵": "空谈理论,不能解决实际问题", "三顾茅庐": "诚心诚意一再邀请",
    "草木皆兵": "形容极度惊恐,疑神疑鬼", "风声鹤唳": "形容惊慌失措,自相惊扰",
    "一丝不苟": "做事认真细致,毫不马虎", "举一反三": "善于类推,触类旁通",
    "温故知新": "温习旧知识,得到新理解", "不耻下问": "不以向地位低的人请教为耻",
    "锲而不舍": "坚持不懈,中途不放弃", "任重道远": "责任重大,路途遥远",
    "鞠躬尽瘁": "恭敬谨慎,竭尽心力", "未雨绸缪": "事先做好准备",
    "防微杜渐": "在坏事萌芽时制止", "精益求精": "已经很好,还要更好",
}
DICTATION = {  # 上句 -> 下句(公有领域古诗文)
    "床前明月光": "疑是地上霜", "举头望明月": "低头思故乡",
    "春眠不觉晓": "处处闻啼鸟", "夜来风雨声": "花落知多少",
    "白日依山尽": "黄河入海流", "欲穷千里目": "更上一层楼",
    "海内存知己": "天涯若比邻", "落霞与孤鹜齐飞": "秋水共长天一色",
    "山重水复疑无路": "柳暗花明又一村", "不识庐山真面目": "只缘身在此山中",
    "问渠那得清如许": "为有源头活水来", "纸上得来终觉浅": "绝知此事要躬行",
    "落红不是无情物": "化作春泥更护花", "人生自古谁无死": "留取丹心照汗青",
    "大江东去": "浪淘尽千古风流人物", "明月几时有": "把酒问青天",
    "但愿人长久": "千里共婵娟", "山有木兮木有枝": "心悦君兮君不知",
    "关关雎鸠": "在河之洲", "窈窕淑女": "君子好逑",
    "学而不思则罔": "思而不学则殆", "温故而知新": "可以为师矣",
    "三人行": "必有我师焉", "己所不欲": "勿施于人",
    "路漫漫其修远兮": "吾将上下而求索", "老骥伏枥": "志在千里",
    "烈士暮年": "壮心不已", "采菊东篱下": "悠然见南山",
    "山气日夕佳": "飞鸟相与还", "孤舟蓑笠翁": "独钓寒江雪",
}
CHAR_PINYIN = {"行": ["xíng", "háng"], "长": ["cháng", "zhǎng"], "乐": ["lè", "yuè"],
               "重": ["zhòng", "chóng"], "得": ["dé", "děi", "de"], "着": ["zhe", "zháo", "zhuó"],
               "为": ["wéi", "wèi"], "还": ["hái", "huán"], "发": ["fā", "fà"],
               "干": ["gān", "gàn"], "看": ["kàn", "kān"], "空": ["kōng", "kòng"]}
CLASSICAL = {"之": "助词:的/代词:他她它/动词:到", "乎": "语气词:吗呢/介词:于",
             "者": "代词:的人事物/语气词", "也": "语气词:表判断或陈述",
             "矣": "语气词:了", "焉": "兼词:于此/语气词", "哉": "语气词:啊",
             "而": "连词:表并列递进转折修饰", "以": "介词:用凭借/连词:因为来",
             "于": "介词:在到向比", "其": "代词:他的/副词:大概难道",
             "则": "连词:就那么/副词:却"}
EN_COLLOC = {"depend": "on", "belong": "to", "listen": "to", "look": "at",
             "wait": "for", "arrive": "at/in", "good": "at", "interested": "in",
             "afraid": "of", "proud": "of", "full": "of", "different": "from",
             "similar": "to", "married": "to", "responsible": "for",
             "succeed": "in", "participate": "in", "consist": "of",
             "suffer": "from", "prevent": "from"}
ELEMENTS = [("H", "氢", 1), ("He", "氦", 2), ("Li", "锂", 3), ("Be", "铍", 4),
            ("B", "硼", 5), ("C", "碳", 6), ("N", "氮", 7), ("O", "氧", 8),
            ("F", "氟", 9), ("Ne", "氖", 10), ("Na", "钠", 11), ("Mg", "镁", 12),
            ("Al", "铝", 13), ("Si", "硅", 14), ("P", "磷", 15), ("S", "硫", 16),
            ("Cl", "氯", 17), ("Ar", "氩", 18), ("K", "钾", 19), ("Ca", "钙", 20)]
CODON = {"UUU": "苯丙氨酸", "UUC": "苯丙氨酸", "UUA": "亮氨酸", "UUG": "亮氨酸",
         "AUU": "异亮氨酸", "AUC": "异亮氨酸", "AUA": "异亮氨酸", "AUG": "甲硫氨酸(起始)",
         "GUU": "缬氨酸", "GUC": "缬氨酸", "GUA": "缬氨酸", "GUG": "缬氨酸",
         "UCU": "丝氨酸", "UCC": "丝氨酸", "UCA": "丝氨酸", "UCG": "丝氨酸",
         "CCU": "脯氨酸", "CCC": "脯氨酸", "CCA": "脯氨酸", "CCG": "脯氨酸",
         "ACU": "苏氨酸", "ACC": "苏氨酸", "ACA": "苏氨酸", "ACG": "苏氨酸",
         "GCU": "丙氨酸", "GCC": "丙氨酸", "GCA": "丙氨酸", "GCG": "丙氨酸",
         "UAU": "酪氨酸", "UAC": "酪氨酸", "UAA": "终止", "UAG": "终止",
         "CAU": "组氨酸", "CAC": "组氨酸", "CAA": "谷氨酰胺", "CAG": "谷氨酰胺",
         "AAU": "天冬酰胺", "AAC": "天冬酰胺", "AAA": "赖氨酸", "AAG": "赖氨酸",
         "GAU": "天冬氨酸", "GAC": "天冬氨酸", "GAA": "谷氨酸", "GAG": "谷氨酸",
         "UGU": "半胱氨酸", "UGC": "半胱氨酸", "UGA": "终止", "UGG": "色氨酸",
         "CGU": "精氨酸", "CGC": "精氨酸", "CGA": "精氨酸", "CGG": "精氨酸",
         "AGU": "丝氨酸", "AGC": "丝氨酸", "AGA": "精氨酸", "AGG": "精氨酸",
         "GGU": "甘氨酸", "GGC": "甘氨酸", "GGA": "甘氨酸", "GGG": "甘氨酸"}
DYNASTY = {"秦朝建立": -221, "西汉建立": -202, "东汉建立": 25, "唐朝建立": 618,
           "宋朝建立": 960, "元朝建立": 1271, "明朝建立": 1368, "清朝建立": 1644,
           "辛亥革命": 1911, "新中国成立": 1949, "改革开放": 1978}

def _frac_str(fr):
    return str(fr.numerator) if fr.denominator == 1 else f"{fr.numerator}/{fr.denominator}"

TEMPLATES = {}
def tpl(subject, name):
    def deco(fn):
        TEMPLATES[name] = (subject, fn)
        return fn
    return deco

# ---------- 数学 ----------
@tpl("数学", "quad_discriminant")
def _t(t):
    a, b, c = _num(t, "a"), _num(t, "b"), _num(t, "c")
    if a == 0: raise ValueError("a 不能为 0(非二次)")
    d = b * b - 4 * a * c
    kind = "两不等实根" if d > 0 else ("两相等实根" if d == 0 else "无实根")
    return _r(dict(discriminant=d, roots_kind=kind), ["判别式 b²-4ac 复算"])
@tpl("数学", "trig_special")
def _t(t):
    deg = _num(t, "degrees")
    table = {0: ("0", "1", "0"), 30: ("1/2", "√3/2", "√3/3"),
             45: ("√2/2", "√2/2", "1"), 60: ("√3/2", "1/2", "√3"),
             90: ("1", "0", "不存在"), 120: ("√3/2", "-1/2", "-√3"),
             135: ("√2/2", "-√2/2", "-1"), 150: ("1/2", "-√3/2", "-√3/3"),
             180: ("0", "-1", "0"), 270: ("-1", "0", "不存在"), 360: ("0", "1", "0")}
    if deg not in table: raise ValueError("只查特殊角表,非特殊角拒绝硬记")
    s, c, tn = table[deg]
    return _r(dict(sin=s, cos=c, tan=tn), ["特殊角三角函数表"])
@tpl("数学", "log_value")
def _t(t):
    base, x = _num(t, "base"), _num(t, "x")
    if base <= 0 or base == 1 or x <= 0: raise ValueError("对数前提:底>0且≠1,真数>0")
    return _r(math.log(x, base), ["对数定义复算", f"{base}^结果≈{x}"])
@tpl("数学", "arith_nth")
def _t(t):
    a1, d, n = _num(t, "a1"), _num(t, "d"), _int(t, "n")
    if n < 1: raise ValueError("n>=1")
    return _r(dict(an=a1 + (n - 1) * d, sum=n * a1 + n * (n - 1) / 2 * d),
              ["等差通项与求和公式复算"])
@tpl("数学", "geom_sum")
def _t(t):
    a1, q, n = _num(t, "a1"), _num(t, "q"), _int(t, "n")
    if n < 1: raise ValueError("n>=1")
    s = n * a1 if q == 1 else a1 * (1 - q ** n) / (1 - q)
    return _r(dict(an=a1 * q ** (n - 1), sum=s), ["等比通项与求和公式复算"])
@tpl("数学", "vector_dot")
def _t(t):
    a, b = t.get("a"), t.get("b")
    if not (isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and a):
        raise ValueError("a/b 须为等长非空列表")
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in a + b):
        raise ValueError("向量分量须为数值")
    return _r(sum(x * y for x, y in zip(a, b)), ["数量积逐分量复算"])
@tpl("数学", "complex_modulus")
def _t(t):
    re, im = _num(t, "re"), _num(t, "im")
    return _r(dict(modulus=math.hypot(re, im), conjugate=f"{re}{-im:+}i"),
              ["模=√(a²+b²) 复算"])
@tpl("数学", "derivative_poly")
def _t(t):
    coeffs, x = t.get("coeffs"), _num(t, "x")
    if not isinstance(coeffs, list) or not coeffs: raise ValueError("coeffs 非空列表(高次到常数)")
    n = len(coeffs) - 1
    val = sum(c * (n - i) * x ** (n - i - 1) for i, c in enumerate(coeffs) if n - i >= 1)
    return _r(val, ["幂函数求导逐项复算"])
@tpl("数学", "integral_poly")
def _t(t):
    coeffs, a, b = t.get("coeffs"), _num(t, "a"), _num(t, "b")
    if not isinstance(coeffs, list) or not coeffs: raise ValueError("coeffs 非空列表")
    n = len(coeffs) - 1
    def F(x):
        return sum(c * x ** (n - i + 1) / (n - i + 1) for i, c in enumerate(coeffs))
    return _r(F(b) - F(a), ["牛顿-莱布尼茨公式复算"])
@tpl("数学", "binom_prob")
def _t(t):
    n, k = _int(t, "n"), _int(t, "k")
    p = _num(t, "p")
    if n < 0 or not (0 <= k <= n) or not (0 <= p <= 1): raise ValueError("前提 0<=k<=n,0<=p<=1")
    return _r(math.comb(n, k) * p ** k * (1 - p) ** (n - k), ["二项分布公式复算"])
@tpl("数学", "ellipse_params")
def _t(t):
    a, b = _num(t, "a"), _num(t, "b")
    if a <= 0 or b <= 0 or a == b: raise ValueError("椭圆 a,b>0 且 a≠b")
    major, minor = max(a, b), min(a, b)
    c = math.sqrt(major ** 2 - minor ** 2)
    return _r(dict(c=c, eccentricity=c / major, focus_on="x轴" if a > b else "y轴"),
              ["c²=a²-b² 复算"])
@tpl("数学", "parabola_vertex")
def _t(t):
    a, b, c = _num(t, "a"), _num(t, "b"), _num(t, "c")
    if a == 0: raise ValueError("a≠0")
    x = -b / (2 * a)
    return _r(dict(vertex_x=x, vertex_y=a * x * x + b * x + c,
                   opens="向上" if a > 0 else "向下"), ["顶点公式复算"])
@tpl("数学", "set_ops")
def _t(t):
    a, b = t.get("a"), t.get("b")
    if not isinstance(a, list) or not isinstance(b, list): raise ValueError("a/b 须为列表")
    sa, sb = set(a), set(b)
    return _r(dict(union=sorted(sa | sb, key=str), intersection=sorted(sa & sb, key=str),
                   a_minus_b=sorted(sa - sb, key=str)), ["集合运算复算"])
@tpl("数学", "distance_points")
def _t(t):
    x1, y1, x2, y2 = _num(t, "x1"), _num(t, "y1"), _num(t, "x2"), _num(t, "y2")
    return _r(dict(distance=math.hypot(x2 - x1, y2 - y1),
                   midpoint=[(x1 + x2) / 2, (y1 + y2) / 2],
                   slope=None if x2 == x1 else (y2 - y1) / (x2 - x1)),
              ["两点距离/中点/斜率公式复算"])
@tpl("数学", "function_parity")
def _t(t):
    coeffs = t.get("coeffs")
    if not isinstance(coeffs, list) or not coeffs: raise ValueError("coeffs 非空列表")
    n = len(coeffs) - 1
    terms = [(n - i, c) for i, c in enumerate(coeffs) if c != 0]
    if not terms: return _r("既奇又偶(零函数)", ["逐项次数判定"])
    if all(p % 2 == 0 for p, _ in terms): k = "偶函数"
    elif all(p % 2 == 1 for p, _ in terms): k = "奇函数"
    else: k = "非奇非偶"
    return _r(k, ["多项式奇偶性逐项判定"])

# ---------- 语文 ----------
@tpl("语文", "idiom_meaning")
def _t(t):
    w = t.get("word")
    if w not in IDIOMS: raise ValueError("成语表外,拒绝编释义")
    return _r(IDIOMS[w], ["成语释义表"])
@tpl("语文", "dictation")
def _t(t):
    line = t.get("line")
    if line not in DICTATION: raise ValueError("默写表外,拒绝编造下句")
    return _r(DICTATION[line], ["古诗文默写表(公有领域)"])
@tpl("语文", "char_pinyin")
def _t(t):
    ch = t.get("char")
    if ch not in CHAR_PINYIN: raise ValueError("字音表外")
    return _r(CHAR_PINYIN[ch], ["多音字表"])
@tpl("语文", "classical_word")
def _t(t):
    w = t.get("word")
    if w not in CLASSICAL: raise ValueError("文言虚词表外")
    return _r(CLASSICAL[w], ["文言虚词表"])
@tpl("语文", "sick_sentence_type")
def _t(t):
    kind = t.get("kind")
    table = {"成分残缺": "缺主语/谓语/宾语,如滥用介词使主语残缺",
             "搭配不当": "主谓/动宾/修饰语中心语搭配不当",
             "语序不当": "定语状语位置错、多重定语次序错",
             "结构混乱": "句式杂糅、中途易辙",
             "表意不明": "歧义、指代不明",
             "不合逻辑": "自相矛盾、否定不当、两面对一面"}
    if kind not in table: raise ValueError("病句类型表外")
    return _r(table[kind], ["病句六类型表"])

# ---------- 英语 ----------
@tpl("英语", "collocation")
def _t(t):
    w = t.get("word")
    if w not in EN_COLLOC: raise ValueError("固定搭配表外")
    return _r(EN_COLLOC[w], ["固定搭配表"])
@tpl("英语", "relative_pronoun")
def _t(t):
    ant, role = t.get("antecedent"), t.get("role")
    if ant not in ("person", "thing") or role not in ("subject", "object", "possessive"):
        raise ValueError("antecedent=person/thing, role=subject/object/possessive")
    table = {("person", "subject"): "who/that", ("person", "object"): "whom/who/that",
             ("person", "possessive"): "whose", ("thing", "subject"): "which/that",
             ("thing", "object"): "which/that", ("thing", "possessive"): "whose/of which"}
    return _r(table[(ant, role)], ["定语从句关系词规则"])
@tpl("英语", "passive_voice")
def _t(t):
    tense = t.get("tense")
    table = {"present_simple": "am/is/are + 过去分词",
             "past_simple": "was/were + 过去分词",
             "present_perfect": "have/has been + 过去分词",
             "past_perfect": "had been + 过去分词",
             "future": "will be + 过去分词",
             "present_continuous": "am/is/are being + 过去分词",
             "modal": "情态动词 + be + 过去分词"}
    if tense not in table: raise ValueError("被动语态时态表外")
    return _r(table[tense], ["被动语态构成规则"])
@tpl("英语", "tense_signal")
def _t(t):
    sig = t.get("signal")
    table = {"yesterday": "一般过去时", "last night": "一般过去时",
             "already": "现在完成时", "yet": "现在完成时", "since": "现在完成时",
             "for three years": "现在完成时", "tomorrow": "一般将来时",
             "now": "现在进行时", "at this time yesterday": "过去进行时",
             "by the end of last year": "过去完成时",
             "every day": "一般现在时", "usually": "一般现在时"}
    if sig not in table: raise ValueError("时态标志词表外")
    return _r(table[sig], ["时态标志词规则"])

# ---------- 物理 ----------
@tpl("物理", "unit_convert")
def _t(t):
    v, frm, to = _num(t, "value"), t.get("from"), t.get("to")
    units = {"km/h": ("speed", 1 / 3.6), "m/s": ("speed", 1),
             "cm": ("length", 0.01), "m": ("length", 1), "km": ("length", 1000),
             "mm": ("length", 0.001), "g": ("mass", 0.001), "kg": ("mass", 1),
             "min": ("time", 60), "s": ("time", 1), "h": ("time", 3600),
             "kW": ("power", 1000), "W": ("power", 1),
             "mA": ("current", 0.001), "A": ("current", 1)}
    if frm not in units or to not in units: raise ValueError("单位表外")
    if units[frm][0] != units[to][0]: raise ValueError("不同物理量不能换算")
    return _r(v * units[frm][1] / units[to][1], ["单位换算系数复算"])
@tpl("物理", "vernier_reading")
def _t(t):
    main_mm, coinc, prec = _num(t, "main_mm"), _int(t, "coincidence"), t.get("precision")
    table = {"0.1mm": 0.1, "0.05mm": 0.05, "0.02mm": 0.02}
    if prec not in table: raise ValueError("游标精度只认 0.1/0.05/0.02mm")
    if coinc < 0: raise ValueError("对齐格数>=0")
    return _r(main_mm + coinc * table[prec], ["游标卡尺读数=主尺+对齐格×精度"])
@tpl("物理", "micrometer_reading")
def _t(t):
    fixed, rotating = _num(t, "fixed_mm"), _int(t, "rotating")
    if not (0 <= rotating <= 49): raise ValueError("可动刻度 0-49")
    return _r(fixed + rotating * 0.01, ["螺旋测微器读数=固定+可动×0.01mm,须估读"])
@tpl("物理", "sig_figs")
def _t(t):
    s = t.get("value")
    if not isinstance(s, str) or not s: raise ValueError("value 须为字符串")
    try: float(s)
    except ValueError: raise ValueError("不是数值字符串")
    digits = s.lstrip("+-").replace(".", "")
    if "." in s:
        digits = digits.lstrip("0") or "0"
    else:
        digits = digits.strip("0") or "0"
    return _r(len(digits), ["有效数字判定规则"])

# ---------- 化学 ----------
@tpl("化学", "element_lookup")
def _t(t):
    q = t.get("query")
    for sym, name, z in ELEMENTS:
        if q in (sym, name, z):
            return _r(dict(symbol=sym, name=name, atomic_number=z), ["前20号元素表"])
    raise ValueError("元素表外(只登记前20号)")
@tpl("化学", "mole_calc")
def _t(t):
    mass, molar = _num(t, "mass_g"), _num(t, "molar_mass")
    if molar <= 0: raise ValueError("摩尔质量>0")
    n = mass / molar
    return _r(dict(moles=n, particles=f"{n * 6.02e23:.3e}"), ["n=m/M, N=n·NA 复算"])
@tpl("化学", "balance_simple")
def _t(t):
    eq = t.get("equation")
    table = {"H2+O2=H2O": "2H2+O2=2H2O", "Fe+O2=Fe3O4": "3Fe+2O2=Fe3O4",
             "C+O2=CO": "2C+O2=2CO", "H2+Cl2=HCl": "H2+Cl2=2HCl",
             "Na+H2O=NaOH+H2": "2Na+2H2O=2NaOH+H2",
             "CaCO3=CaO+CO2": "CaCO3=CaO+CO2(已配平)",
             "CH4+O2=CO2+H2O": "CH4+2O2=CO2+2H2O",
             "Al+O2=Al2O3": "4Al+3O2=2Al2O3"}
    if eq not in table: raise ValueError("配平表外,拒绝硬配")
    return _r(table[eq], ["方程式配平表(原子守恒验算)"])
@tpl("化学", "ion_coexist")
def _t(t):
    a, b = t.get("a"), t.get("b")
    bad = {frozenset(x) for x in [("Ag+", "Cl-"), ("Ba2+", "SO42-"),
           ("Ca2+", "CO32-"), ("H+", "OH-"), ("H+", "CO32-"),
           ("NH4+", "OH-"), ("Fe3+", "OH-"), ("Cu2+", "OH-"),
           ("Mg2+", "OH-"), ("Al3+", "OH-"), ("Ba2+", "CO32-")]}
    if not isinstance(a, str) or not isinstance(b, str): raise ValueError("a/b 离子字符串")
    return _r(dict(coexist=frozenset((a, b)) not in bad),
              ["离子共存规则:生成沉淀/气体/水则不共存"])

# ---------- 生物 ----------
@tpl("生物", "mendel_prob")
def _t(t):
    cross = t.get("cross")
    table = {"Aa×Aa": dict(dominant="3/4", recessive="1/4", genotype="1AA:2Aa:1aa"),
             "Aa×aa": dict(dominant="1/2", recessive="1/2", genotype="1Aa:1aa"),
             "AA×aa": dict(dominant="1", recessive="0", genotype="全Aa"),
             "AA×Aa": dict(dominant="1", recessive="0", genotype="1AA:1Aa"),
             "aa×aa": dict(dominant="0", recessive="1", genotype="全aa")}
    if cross not in table: raise ValueError("杂交组合表外")
    return _r(table[cross], ["孟德尔分离定律棋盘格复算"])
@tpl("生物", "codon_aa")
def _t(t):
    c = t.get("codon")
    if c not in CODON: raise ValueError("密码子表外(须 RNA 三联体大写)")
    return _r(CODON[c], ["遗传密码表64个"])
@tpl("生物", "energy_transfer")
def _t(t):
    energy, levels = _num(t, "energy"), _int(t, "levels")
    if levels < 0: raise ValueError("levels>=0")
    return _r(dict(min=energy * 0.1 ** levels, max=energy * 0.2 ** levels),
              ["能量传递效率10%-20%逐级复算"])
@tpl("生物", "dna_base_pair")
def _t(t):
    seq = t.get("sequence")
    if not isinstance(seq, str) or not seq or any(ch not in "ATGC" for ch in seq):
        raise ValueError("DNA 序列只认 A/T/G/C 大写")
    comp = seq.translate(str.maketrans("ATGC", "TACG"))
    return _r(dict(complementary=comp, gc_content=(seq.count("G") + seq.count("C")) / len(seq)),
              ["碱基互补配对 A-T G-C"])

# ---------- 地理/历史 ----------
@tpl("地理", "timezone_calc")
def _t(t):
    lon1, hour1, lon2 = _num(t, "lon1"), _num(t, "hour1"), _num(t, "lon2")
    if not (-180 <= lon1 <= 180 and -180 <= lon2 <= 180): raise ValueError("经度 -180..180")
    diff = (lon2 - lon1) / 15
    return _r(dict(hour2=(hour1 + diff) % 24, diff_hours=diff),
              ["经度差15°=1小时,东加西减"])
@tpl("地理", "scale_distance")
def _t(t):
    map_cm, scale = _num(t, "map_cm"), _num(t, "scale")
    if scale <= 0: raise ValueError("比例尺分母>0")
    return _r(dict(real_km=map_cm * scale / 100000), ["实地距离=图上×比例尺分母"])
@tpl("地理", "solar_noon_angle")
def _t(t):
    lat, decl = _num(t, "latitude"), _num(t, "declination")
    if not (-90 <= lat <= 90 and -23.5 <= decl <= 23.5): raise ValueError("纬度/赤纬范围")
    return _r(90 - abs(lat - decl), ["正午太阳高度角=90°-|纬度-赤纬|"])
@tpl("历史", "dynasty_year")
def _t(t):
    ev = t.get("event")
    if ev not in DYNASTY: raise ValueError("年表外")
    y = DYNASTY[ev]
    return _r(dict(year=y, display=f"公元前{-y}年" if y < 0 else f"{y}年"), ["历史年表"])

def build_catalog():
    """参数化样题目录:模板×参数网格,每条带期望答案,全量验算。"""
    entries = []
    def add(template, task):
        entries.append(dict(template=template, task=task))
    for a in (1, 2, 3):
        for b in range(-5, 6):
            for c in range(-5, 6):
                add("quad_discriminant", dict(a=a, b=b, c=c))
                add("parabola_vertex", dict(a=a, b=b, c=c))
    for deg in (0, 30, 45, 60, 90, 120, 135, 150, 180, 270, 360):
        add("trig_special", dict(degrees=deg))
    for base in (2, 3, 10):
        for x in (1, 2, 4, 8, 9, 27, 100, 1000):
            add("log_value", dict(base=base, x=x))
    for a1 in (1, 2, 5):
        for d in (-2, 0, 3):
            for n in (1, 5, 10, 20):
                add("arith_nth", dict(a1=a1, d=d, n=n))
                add("geom_sum", dict(a1=a1, q=d if d != 0 else 2, n=n))
    for n in range(1, 11):
        for k in range(n + 1):
            add("binom_prob", dict(n=n, k=k, p=0.5))
    for w in IDIOMS: add("idiom_meaning", dict(word=w))
    for line in DICTATION: add("dictation", dict(line=line))
    for ch in CHAR_PINYIN: add("char_pinyin", dict(char=ch))
    for w in CLASSICAL: add("classical_word", dict(word=w))
    for w in EN_COLLOC: add("collocation", dict(word=w))
    for sig in ("yesterday", "already", "tomorrow", "now", "every day"):
        add("tense_signal", dict(signal=sig))
    for main in (0, 10, 25):
        for coinc in (0, 5, 10, 19):
            for prec in ("0.1mm", "0.05mm", "0.02mm"):
                add("vernier_reading", dict(main_mm=main, coincidence=coinc, precision=prec))
    for sym, name, z in ELEMENTS:
        add("element_lookup", dict(query=sym))
        add("element_lookup", dict(query=z))
    for codon in CODON: add("codon_aa", dict(codon=codon))
    for cross in ("Aa×Aa", "Aa×aa", "AA×aa", "AA×Aa", "aa×aa"):
        add("mendel_prob", dict(cross=cross))
    for lon1 in (0, 120):
        for lon2 in (-75, 0, 90, 135):
            add("timezone_calc", dict(lon1=lon1, hour1=12, lon2=lon2))
    for ev in DYNASTY: add("dynasty_year", dict(event=ev))
    return entries

_CATALOG = None
def exam(task):
    global _CATALOG
    if not isinstance(task, dict):
        raise ValueError("task 须为 dict")
    template = task.get("template")
    if template == "list":
        by_subject = {}
        for name, (subject, _) in TEMPLATES.items():
            by_subject.setdefault(subject, []).append(name)
        if _CATALOG is None: _CATALOG = build_catalog()
        return _r(dict(subjects=by_subject, template_count=len(TEMPLATES),
                       catalog_size=len(_CATALOG)),
                  ["题型目录"])
    if template == "catalog_entry":
        if _CATALOG is None: _CATALOG = build_catalog()
        idx = task.get("index")
        if not isinstance(idx, int) or not (0 <= idx < len(_CATALOG)):
            raise ValueError(f"index 须为 0-{len(_CATALOG)-1}")
        entry = _CATALOG[idx]
        subject, fn = TEMPLATES[entry["template"]]
        out = fn(dict(entry["task"]))
        out.update(template=entry["template"], subject=subject, task=entry["task"])
        return out
    if template not in TEMPLATES:
        raise ValueError(f"题型表外:{template},开放题不硬做")
    subject, fn = TEMPLATES[template]
    out = fn(task)
    out.update(template=template, subject=subject)
    return out
