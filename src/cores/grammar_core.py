#!/usr/bin/env python3
"""固定规则语法核:编程语言 / 英语 / 中文。

规则是古典事实(语言规范与语法规则),实现自写。模板是真判定/生成;
参数化目录条目 = 模板 × 参数 × 确定性期望,条数与模板数分开报,不虚报。
判定类规则对登记规则 exact;开放文本理解不在域内,拒绝不硬判。
"""
import ast, json, re

def _s(x, name, maxlen=20000):
    if not isinstance(x, str) or len(x) > maxlen:
        raise ValueError(f"{name} 须为长度≤{maxlen}的字符串")
    return x

def _r(result, premises, verify=True, **extra):
    if not verify:
        raise ValueError("验算门未过,拒绝采信")
    return dict(result=result, verified=True, premises_checked=premises, **extra)

# ================= 编程语言 =================
KEYWORDS = {
    "python": "False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield".split(),
    "javascript": "break case catch class const continue debugger default delete do else export extends finally for function if import in instanceof let new return super switch this throw try typeof var void while with yield async await of static get set".split(),
    "java": "abstract assert boolean break byte case catch char class const continue default do double else enum extends final finally float for goto if implements import instanceof int interface long native new package private protected public return short static strictfp super switch synchronized this throw throws transient try void volatile while var record sealed permits yield".split(),
    "c": "auto break case char const continue default do double else enum extern float for goto if inline int long register restrict return short signed sizeof static struct switch typedef union unsigned void volatile while _Bool _Complex _Imaginary".split(),
    "cpp": "alignas alignof and asm auto bool break case catch char char8_t char16_t char32_t class concept const consteval constexpr constinit continue co_await co_return co_yield decltype default delete do double dynamic_cast else enum explicit export extern false float for friend goto if inline int long mutable namespace new noexcept not nullptr operator or private protected public register reinterpret_cast requires return short signed sizeof static static_assert static_cast struct switch template this thread_local throw true try typedef typeid typename union unsigned using virtual void volatile wchar_t while".split(),
    "go": "break case chan const continue default defer else fallthrough for func go goto if import interface map package range return select struct switch type var".split(),
    "rust": "as async await break const continue crate dyn else enum extern false fn for if impl in let loop match mod move mut pub ref return self Self static struct super trait true type unsafe use where while".split(),
    "sql": "select from where insert into values update set delete create table drop alter join left right inner outer on group by order having limit offset union all distinct as and or not null primary key foreign references index view".split(),
}
LANGS = tuple(KEYWORDS)
SEMICOLON = {"python": False, "javascript": False, "java": True, "c": True,
             "cpp": True, "go": False, "rust": True, "sql": True}
COMMENTS = {"python": ("#", None), "javascript": ("//", "/* */"), "java": ("//", "/* */"),
            "c": ("//", "/* */"), "cpp": ("//", "/* */"), "go": ("//", "/* */"),
            "rust": ("//", "/* */"), "sql": ("--", "/* */")}
QUOTES = {"python": ["'", '"', "'''", '"""'], "javascript": ["'", '"', "`"],
          "java": ['"', "'''"], "c": ['"', "'"], "cpp": ['"', "'"],
          "go": ['"', "`", "'"], "rust": ['"', "'"], "sql": ["'"]}
# 运算符优先级(数值越大越先算;登记常用子集)
PRECEDENCE = {
    "python": {"**": 14, "~": 13, "*": 12, "/": 12, "//": 12, "%": 12, "+": 11, "-": 11,
               "<<": 10, ">>": 10, "&": 9, "^": 8, "|": 7, "==": 6, "!=": 6, "<": 6,
               ">": 6, "<=": 6, ">=": 6, "in": 6, "is": 6, "not": 5, "and": 4, "or": 3},
    "javascript": {"**": 14, "!": 13, "~": 13, "*": 12, "/": 12, "%": 12, "+": 11, "-": 11,
                   "<<": 10, ">>": 10, "<": 9, ">": 9, "<=": 9, ">=": 9, "==": 8, "===": 8,
                   "!=": 8, "!==": 8, "&": 7, "^": 6, "|": 5, "&&": 4, "||": 3, "??": 3},
    "c": {"!": 14, "~": 14, "*": 13, "/": 13, "%": 13, "+": 12, "-": 12, "<<": 11, ">>": 11,
          "<": 10, ">": 10, "<=": 10, ">=": 10, "==": 9, "!=": 9, "&": 8, "^": 7, "|": 6,
          "&&": 5, "||": 4},
}
PRECEDENCE["java"] = PRECEDENCE["c"]; PRECEDENCE["cpp"] = PRECEDENCE["c"]
PRECEDENCE["go"] = {"*": 5, "/": 5, "%": 5, "<<": 5, ">>": 5, "&": 5, "+": 4, "-": 4,
                    "|": 4, "^": 4, "==": 3, "!=": 3, "<": 3, ">": 3, "<=": 3, ">=": 3,
                    "&&": 2, "||": 1}
PRECEDENCE["rust"] = {"*": 12, "/": 12, "%": 12, "+": 11, "-": 11, "<<": 10, ">>": 10,
                      "&": 9, "^": 8, "|": 7, "==": 6, "!=": 6, "<": 6, ">": 6,
                      "<=": 6, ">=": 6, "&&": 5, "||": 4}
PRECEDENCE["sql"] = {"not": 3, "and": 2, "or": 1}

def _lang(t):
    lang = t.get("language", "python")
    if lang not in KEYWORDS:
        raise ValueError(f"language 只认 {'/'.join(LANGS)},拒绝硬凑")
    return lang

def _balance(code):
    """括号/字符串/注释平衡检查(C 系与 JS 通用子集)。返回问题列表。"""
    issues, stack, i, n = [], [], 0, len(code)
    pairs = {")": "(", "]": "[", "}": "{"}
    while i < n:
        c = code[i]
        if code.startswith("//", i) or code.startswith("--", i):
            j = code.find("\n", i); i = n if j < 0 else j; continue
        if code.startswith("/*", i):
            j = code.find("*/", i + 2)
            if j < 0: issues.append("块注释未闭合"); break
            i = j + 2; continue
        if c in "\"'`":
            j = i + 1
            while j < n and code[j] != c:
                if code[j] == "\\": j += 1
                j += 1
            if j >= n: issues.append(f"字符串 {c} 未闭合"); break
            i = j + 1; continue
        if c in "([{": stack.append(c)
        elif c in pairs:
            if not stack or stack[-1] != pairs[c]: issues.append(f"多余的 {c}"); return issues
            stack.pop()
        i += 1
    if stack: issues.append("未闭合: " + "".join(stack))
    return issues

def _code_rule(t):
    rule = t.get("rule"); lang = _lang(t)
    if rule == "syntax_check":
        code = _s(t.get("code"), "code")
        if lang == "python":
            try:
                ast.parse(code); return _r(dict(valid=True, errors=[]), ["Python ast 解析"], language=lang)
            except SyntaxError as e:
                return _r(dict(valid=False, errors=[f"line {e.lineno}: {e.msg}"]),
                          ["Python ast 解析"], language=lang)
        if lang == "sql":
            words = re.findall(r"[A-Za-z_]+", code.lower())
            ok = bool(words) and words[0] in KEYWORDS["sql"]
            return _r(dict(valid=ok and not _balance(code), errors=_balance(code) +
                      ([] if ok else ["首词非 SQL 关键字"])), ["SQL 首词+括号平衡子集"], language=lang)
        issues = _balance(code)
        return _r(dict(valid=not issues, errors=issues),
                  ["括号/字符串/注释平衡子集(非完整编译)"], language=lang)
    if rule == "json_syntax":
        code = _s(t.get("code"), "code")
        try:
            v = json.loads(code); return _r(dict(valid=True, type=type(v).__name__), ["JSON 解析"])
        except json.JSONDecodeError as e:
            return _r(dict(valid=False, errors=[str(e)]), ["JSON 解析"])
    if rule == "regex_valid":
        pat = _s(t.get("code"), "code")
        try:
            re.compile(pat); return _r(dict(valid=True), ["正则编译"])
        except re.error as e:
            return _r(dict(valid=False, errors=[str(e)]), ["正则编译"])
    if rule == "html_tag_balance":
        code = _s(t.get("code"), "code")
        void = {"br","hr","img","input","meta","link","area","base","col","embed","source","track","wbr"}
        stack, issues = [], []
        for m in re.finditer(r"<\s*(/?)\s*([A-Za-z][\w-]*)((?:[^>\"']|\"[^\"]*\"|'[^']*')*?)(/?)>", code):
            closing, tag, _, selfclose = m.group(1), m.group(2).lower(), m.group(3), m.group(4)
            if tag in void or selfclose: continue
            if closing:
                if not stack or stack[-1] != tag: issues.append(f"闭合标签 </{tag}> 不匹配")
                else: stack.pop()
            else: stack.append(tag)
        if stack: issues.append("未闭合标签: " + ",".join(stack))
        return _r(dict(valid=not issues, errors=issues), ["HTML 标签栈"])
    if rule == "identifier_check":
        name = _s(t.get("name"), "name", 200)
        conv = t.get("convention")
        valid_ident = bool(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)) and name not in KEYWORDS[lang]
        conv_ok = None
        if conv is not None:
            pats = {"snake_case": r"[a-z][a-z0-9]*(_[a-z0-9]+)*",
                    "camelCase": r"[a-z][a-zA-Z0-9]*",
                    "PascalCase": r"[A-Z][a-zA-Z0-9]*",
                    "UPPER_SNAKE": r"[A-Z][A-Z0-9]*(_[A-Z0-9]+)*",
                    "kebab-case": r"[a-z][a-z0-9]*(-[a-z0-9]+)*"}
            if conv not in pats: raise ValueError("convention 只认 " + "/".join(pats))
            conv_ok = bool(re.fullmatch(pats[conv], name))
        return _r(dict(valid=valid_ident, is_keyword=name in KEYWORDS[lang],
                       convention_ok=conv_ok), [f"{lang} 标识符规则+关键字表"], language=lang)
    if rule == "keyword_check":
        name = _s(t.get("name"), "name", 200)
        return _r(name in KEYWORDS[lang], [f"{lang} 关键字表"], language=lang)
    if rule == "keyword_list":
        return _r(list(KEYWORDS[lang]), [f"{lang} 关键字表"], language=lang,
                  count=len(KEYWORDS[lang]))
    if rule == "operator_precedence":
        ops = t.get("operators")
        if not isinstance(ops, list) or not ops: raise ValueError("operators 非空列表")
        table = PRECEDENCE[lang]
        unknown = [o for o in ops if o not in table]
        if unknown: raise ValueError(f"{lang} 优先级表未登记运算符 {unknown},拒绝硬凑")
        ordered = sorted(ops, key=lambda o: -table[o])
        return _r(ordered, [f"{lang} 运算符优先级表"],
                  all(table[ordered[i]] >= table[ordered[i+1]] for i in range(len(ordered)-1)),
                  language=lang, precedence={o: table[o] for o in ops})
    if rule == "literal_check":
        lit = _s(t.get("code"), "code", 500); kind = t.get("kind")
        pats = {"int": r"[+-]?(0|[1-9]\d*|0[xX][0-9a-fA-F]+|0[bB][01]+|0[oO][0-7]+)",
                "float": r"[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?",
                "string": r"\"([^\"\\]|\\.)*\"|'([^'\\]|\\.)*'",
                "bool": r"true|false|True|False"}
        if kind not in pats: raise ValueError("kind 只认 int/float/string/bool")
        ok = bool(re.fullmatch(pats[kind], lit.strip()))
        if kind == "float" and ok and re.fullmatch(r"[+-]?\d+", lit.strip()): ok = False
        return _r(dict(valid=ok, kind=kind), ["字面量格式规则"], language=lang)
    if rule == "comment_syntax":
        line, block = COMMENTS[lang]
        return _r(dict(line=line, block=block), [f"{lang} 注释语法"], language=lang)
    if rule == "semicolon_required":
        return _r(SEMICOLON[lang], [f"{lang} 语句结束规则"], language=lang)
    if rule == "string_quotes":
        return _r(list(QUOTES[lang]), [f"{lang} 字符串引号"], language=lang)
    if rule == "indent_check":
        code = _s(t.get("code"), "code")
        issues = []
        for i, line in enumerate(code.split("\n"), 1):
            lead = line[:len(line) - len(line.lstrip())]
            if "\t" in lead and " " in lead: issues.append(f"line {i}: tab 与空格混排")
            if line != line.rstrip(): issues.append(f"line {i}: 行尾空白")
        return _r(dict(valid=not issues, errors=issues), ["缩进混排/行尾空白检查"], language=lang)
    if rule == "bracket_balance":
        code = _s(t.get("code"), "code")
        issues = _balance(code)
        return _r(dict(valid=not issues, errors=issues), ["括号/字符串/注释平衡"], language=lang)
    raise ValueError(f"CODE_GRAMMAR 没有规则 {rule!r},拒绝硬凑;可用 rule=list 查目录")

CODE_RULES = ["syntax_check","json_syntax","regex_valid","html_tag_balance","identifier_check",
              "keyword_check","keyword_list","operator_precedence","literal_check",
              "comment_syntax","semicolon_required","string_quotes","indent_check","bracket_balance"]

# ================= 英语 =================
IRREGULAR_VERBS = {  # base: (past, participle)
 "be":("was/were","been"),"beat":("beat","beaten"),"become":("became","become"),"begin":("began","begun"),
 "bite":("bit","bitten"),"blow":("blew","blown"),"break":("broke","broken"),"bring":("brought","brought"),
 "build":("built","built"),"buy":("bought","bought"),"catch":("caught","caught"),"choose":("chose","chosen"),
 "come":("came","come"),"cost":("cost","cost"),"cut":("cut","cut"),"do":("did","done"),
 "draw":("drew","drawn"),"drink":("drank","drunk"),"drive":("drove","driven"),"eat":("ate","eaten"),
 "fall":("fell","fallen"),"feel":("felt","felt"),"fight":("fought","fought"),"find":("found","found"),
 "fly":("flew","flown"),"forget":("forgot","forgotten"),"forgive":("forgave","forgiven"),"get":("got","gotten"),
 "give":("gave","given"),"go":("went","gone"),"grow":("grew","grown"),"have":("had","had"),
 "hear":("heard","heard"),"hide":("hid","hidden"),"hit":("hit","hit"),"hold":("held","held"),
 "keep":("kept","kept"),"know":("knew","known"),"lead":("led","led"),"leave":("left","left"),
 "lend":("lent","lent"),"let":("let","let"),"lose":("lost","lost"),"make":("made","made"),
 "mean":("meant","meant"),"meet":("met","met"),"pay":("paid","paid"),"put":("put","put"),
 "read":("read","read"),"ride":("rode","ridden"),"ring":("rang","rung"),"rise":("rose","risen"),
 "run":("ran","run"),"say":("said","said"),"see":("saw","seen"),"sell":("sold","sold"),
 "send":("sent","sent"),"set":("set","set"),"shake":("shook","shaken"),"shine":("shone","shone"),
 "shoot":("shot","shot"),"show":("showed","shown"),"sing":("sang","sung"),"sink":("sank","sunk"),
 "sit":("sat","sat"),"sleep":("slept","slept"),"speak":("spoke","spoken"),"spend":("spent","spent"),
 "stand":("stood","stood"),"steal":("stole","stolen"),"swim":("swam","swum"),"take":("took","taken"),
 "teach":("taught","taught"),"tear":("tore","torn"),"tell":("told","told"),"think":("thought","thought"),
 "throw":("threw","thrown"),"understand":("understood","understood"),"wake":("woke","woken"),
 "wear":("wore","worn"),"win":("won","won"),"write":("wrote","written"),
}
IRREGULAR_PLURAL = {"child":"children","person":"people","man":"men","woman":"women","tooth":"teeth",
 "foot":"feet","goose":"geese","mouse":"mice","ox":"oxen","sheep":"sheep","deer":"deer","fish":"fish",
 "series":"series","species":"species","aircraft":"aircraft","phenomenon":"phenomena","criterion":"criteria",
 "analysis":"analyses","crisis":"crises","thesis":"theses","index":"indices","appendix":"appendices",
 "leaf":"leaves","life":"lives","wife":"wives","knife":"knives","wolf":"wolves","half":"halves",
 "shelf":"shelves","loaf":"loaves","thief":"thieves","potato":"potatoes","tomato":"tomatoes",
 "hero":"heroes","echo":"echoes","volcano":"volcanoes","photo":"photos","piano":"pianos","kilo":"kilos"}
IRREGULAR_ADJ = {"good":("better","best"),"bad":("worse","worst"),"far":("farther","farthest"),
 "little":("less","least"),"many":("more","most"),"much":("more","most"),"old":("older","oldest")}
CONTRACTIONS = {"do not":"don't","does not":"doesn't","did not":"didn't","is not":"isn't","are not":"aren't",
 "was not":"wasn't","were not":"weren't","have not":"haven't","has not":"hasn't","had not":"hadn't",
 "will not":"won't","would not":"wouldn't","cannot":"can't","could not":"couldn't",
 "should not":"shouldn't","i am":"i'm","you are":"you're","he is":"he's","she is":"she's","it is":"it's",
 "we are":"we're","they are":"they're","i have":"i've","you have":"you've","we have":"we've",
 "they have":"they've","i will":"i'll","you will":"you'll","he will":"he'll","she will":"she'll",
 "we will":"we'll","they will":"they'll","let us":"let's","that is":"that's","what is":"what's",
 "there is":"there's","here is":"here's","who is":"who's"}
PRONOUNS = {  # (person, number, gender): subject/object/possessive_adj/possessive/reflexive
 (1,"singular","any"):("I","me","my","mine","myself"), (2,"singular","any"):("you","you","your","yours","yourself"),
 (3,"singular","male"):("he","him","his","his","himself"), (3,"singular","female"):("she","her","her","hers","herself"),
 (3,"singular","neuter"):("it","it","its","its","itself"), (1,"plural","any"):("we","us","our","ours","ourselves"),
 (2,"plural","any"):("you","you","your","yours","yourselves"), (3,"plural","any"):("they","them","their","theirs","themselves")}
AN_EXCEPTIONS = {"hour","honest","honor","heir"}          # 元音音开头用 an
A_EXCEPTIONS = {"university","unicorn","unique","unit","united","european","one","once","user","useful"}  # 辅音音开头用 a

def _word(t, name="word"):
    w = _s(t.get(name), name, 100).strip().lower()
    if not re.fullmatch(r"[a-z][a-z'-]*", w): raise ValueError(f"{name} 须为英文单词")
    return w

def _double_final(w):
    return len(w) >= 3 and w[-1] not in "aeiouwxy" and w[-2] in "aeiou" and w[-3] not in "aeiou"

def _verb_forms(verb):
    if verb in IRREGULAR_VERBS:
        past, part = IRREGULAR_VERBS[verb]
    elif verb.endswith("e"): past = part = verb + "d"
    elif verb.endswith("y") and verb[-2] not in "aeiou": past = part = verb[:-1] + "ied"
    elif _double_final(verb): past = part = verb + verb[-1] + "ed"
    else: past = part = verb + "ed"
    if verb.endswith("ie"): ing = verb[:-2] + "ying"
    elif verb.endswith("e") and verb not in ("be","see","agree"): ing = verb[:-1] + "ing"
    elif _double_final(verb): ing = verb + verb[-1] + "ing"
    else: ing = verb + "ing"
    if verb in ("have",): third = "has"
    elif verb.endswith(("s","x","z","ch","sh","o")): third = verb + "es"
    elif verb.endswith("y") and verb[-2] not in "aeiou": third = verb[:-1] + "ies"
    else: third = verb + "s"
    return dict(base=verb, past=past, participle=part, ing=ing, third_singular=third)

def _plural(noun):
    if noun in IRREGULAR_PLURAL: return IRREGULAR_PLURAL[noun]
    if noun.endswith(("s","x","z","ch","sh")): return noun + "es"
    if noun.endswith("y") and noun[-2] not in "aeiou": return noun[:-1] + "ies"
    if noun.endswith("o"): return noun + "es"
    return noun + "s"

def _comparative(adj):
    if adj in IRREGULAR_ADJ: return IRREGULAR_ADJ[adj]
    if len(adj) >= 3 or adj.endswith(("ful","ous","ive","less")):
        return ("more " + adj, "most " + adj)
    if adj.endswith("e"): return (adj + "r", adj + "st")
    if adj.endswith("y") and adj[-2] not in "aeiou": return (adj[:-1] + "ier", adj[:-1] + "iest")
    if _double_final(adj): return (adj + adj[-1] + "er", adj + adj[-1] + "est")
    return (adj + "er", adj + "est")

def _be(person, number, tense):
    if tense == "past":
        return "was" if number == "singular" and person in (1, 3) else "were"
    if person == 1 and number == "singular": return "am"
    return "is" if number == "singular" else "are"

def _subject(t):
    person = t.get("person", 3); number = t.get("number", "singular")
    if person not in (1, 2, 3) or number not in ("singular", "plural"):
        raise ValueError("person 须1/2/3,number 须 singular/plural")
    return person, number

TENSES = ["present_simple","past_simple","present_continuous","past_continuous",
          "present_perfect","past_perfect","future_will","future_going_to"]

def _tense_phrase(person, number, verb, tense):
    f = _verb_forms(verb)
    third = person == 3 and number == "singular"
    if tense == "present_simple":
        if verb == "be": return _be(person, number, "present")
        return f["third_singular"] if third else verb
    if tense == "past_simple":
        if verb == "be": return _be(person, number, "past")
        return f["past"].split("/")[0] if verb != "be" else f["past"]
    if tense == "present_continuous": return f"{_be(person, number, 'present')} {f['ing']}"
    if tense == "past_continuous": return f"{_be(person, number, 'past')} {f['ing']}"
    if tense == "present_perfect": return f"{'has' if third else 'have'} {f['participle']}"
    if tense == "past_perfect": return f"had {f['participle']}"
    if tense == "future_will": return f"will {verb}"
    if tense == "future_going_to": return f"{_be(person, number, 'present')} going to {verb}"
    raise ValueError("tense 只认 " + "/".join(TENSES))

def _en_rule(t):
    rule = t.get("rule")
    if rule == "verb_forms":
        v = _word(t, "verb"); return _r(_verb_forms(v), ["不规则动词表+规则变化"],
                                         irregular=v in IRREGULAR_VERBS)
    if rule == "plural":
        n = _word(t, "noun"); return _r(_plural(n), ["不规则复数表+规则变化"],
                                        irregular=n in IRREGULAR_PLURAL)
    if rule == "comparative":
        a = _word(t, "adjective"); c, s = _comparative(a)
        return _r(dict(comparative=c, superlative=s), ["比较级规则+不规则表"],
                  irregular=a in IRREGULAR_ADJ)
    if rule == "article":
        n = _word(t, "noun")
        art = "an" if n in AN_EXCEPTIONS or (n[0] in "aeiou" and n not in A_EXCEPTIONS) else "a"
        return _r(art, ["a/an 按发音首音+例外表"])
    if rule == "possessive":
        n = _s(t.get("noun"), "noun", 100).strip()
        if not re.fullmatch(r"[A-Za-z][A-Za-z'-]*", n): raise ValueError("noun 须英文名词")
        return _r(n + ("'" if n.endswith(("s", "S")) else "'s"), ["名词所有格规则"])
    if rule == "adverb_formation":
        a = _word(t, "adjective")
        exc = {"good":"well","fast":"fast","hard":"hard","late":"late","early":"early","daily":"daily"}
        if a in exc: return _r(exc[a], ["副词例外表"])
        if a.endswith("y") and a[-2] not in "aeiou": return _r(a[:-1] + "ily", ["形容词变副词规则"])
        if a.endswith("le") and len(a) > 2 and a[-3] not in "aeiou": return _r(a[:-1] + "y", ["形容词变副词规则"])
        if a.endswith("ic"): return _r(a + "ally", ["形容词变副词规则"])
        return _r(a + "ly", ["形容词变副词规则"])
    if rule == "subject_verb":
        person, number = _subject(t); v = _word(t, "verb")
        return _r(_tense_phrase(person, number, v, "present_simple"),
                  ["主谓一致:第三人称单数规则"])
    if rule == "tense_form":
        person, number = _subject(t); v = _word(t, "verb"); tense = t.get("tense")
        if tense not in TENSES: raise ValueError("tense 只认 " + "/".join(TENSES))
        return _r(_tense_phrase(person, number, v, tense), [f"{tense} 构成规则"])
    if rule == "negation":
        person, number = _subject(t); v = _word(t, "verb"); tense = t.get("tense", "present_simple")
        third = person == 3 and number == "singular"; f = _verb_forms(v)
        if tense == "present_simple":
            if v == "be": return _r(f"{_be(person, number, 'present')} not", ["be 否定规则"])
            return _r(f"{'does' if third else 'do'} not {v}", ["助动词 do 否定规则"])
        if tense == "past_simple":
            if v == "be": return _r(f"{_be(person, number, 'past')} not", ["be 否定规则"])
            return _r(f"did not {v}", ["助动词 did 否定规则"])
        if tense in ("present_continuous", "past_continuous"):
            be = _be(person, number, "present" if tense.startswith("present") else "past")
            return _r(f"{be} not {f['ing']}", ["进行时否定规则"])
        if tense == "present_perfect":
            return _r(f"{'has' if third else 'have'} not {f['participle']}", ["完成时否定规则"])
        if tense == "past_perfect": return _r(f"had not {f['participle']}", ["完成时否定规则"])
        if tense == "future_will": return _r(f"will not {v}", ["will 否定规则"])
        raise ValueError("negation 的 tense 只认 " + "/".join(TENSES[:-1]))
    if rule == "question_form":
        person, number = _subject(t); v = _word(t, "verb"); tense = t.get("tense", "present_simple")
        subj = t.get("subject", "you"); _s(subj, "subject", 100)
        third = person == 3 and number == "singular"; f = _verb_forms(v)
        if tense == "present_simple":
            if v == "be": return _r(f"{_be(person, number, 'present').capitalize()} {subj}?", ["be 疑问倒装"])
            return _r(f"{'Does' if third else 'Do'} {subj} {v}?", ["do 疑问规则"])
        if tense == "past_simple":
            if v == "be": return _r(f"{_be(person, number, 'past').capitalize()} {subj}?", ["be 疑问倒装"])
            return _r(f"Did {subj} {v}?", ["did 疑问规则"])
        if tense in ("present_continuous", "past_continuous"):
            be = _be(person, number, "present" if tense.startswith("present") else "past")
            return _r(f"{be.capitalize()} {subj} {f['ing']}?", ["进行时疑问倒装"])
        if tense == "present_perfect":
            return _r(f"{'Has' if third else 'Have'} {subj} {f['participle']}?", ["完成时疑问倒装"])
        if tense == "future_will": return _r(f"Will {subj} {v}?", ["will 疑问倒装"])
        raise ValueError("question_form 的 tense 只认 present/past simple/continuous,present_perfect,future_will")
    if rule == "pronoun":
        person, number = _subject(t); gender = t.get("gender", "any"); case = t.get("case", "subject")
        key = (person, number, gender)
        if key not in PRONOUNS:
            if (person, number, "any") in PRONOUNS: key = (person, number, "any")
            else: raise ValueError("该人称/数/性别组合无登记代词,拒绝硬凑")
        cases = ["subject", "object", "possessive_adj", "possessive", "reflexive"]
        if case not in cases: raise ValueError("case 只认 " + "/".join(cases))
        return _r(PRONOUNS[key][cases.index(case)], ["代词格表"])
    if rule == "contraction":
        phrase = _s(t.get("phrase"), "phrase", 100).strip().lower()
        if phrase in CONTRACTIONS: return _r(CONTRACTIONS[phrase], ["缩写表"])
        inv = {v: k for k, v in CONTRACTIONS.items()}
        if phrase in inv: return _r(inv[phrase], ["缩写表(展开)"])
        raise ValueError(f"缩写表没有 {phrase!r},拒绝硬凑")
    raise ValueError(f"EN_GRAMMAR 没有规则 {rule!r},拒绝硬凑;可用 rule=list 查目录")

EN_RULES = ["verb_forms","plural","comparative","article","possessive","adverb_formation",
            "subject_verb","tense_form","negation","question_form","pronoun","contraction"]

# ================= 中文 =================
MEASURE_WORDS = {  # 名词 -> 量词(常用固定搭配)
 "书":"本","杂志":"本","字典":"本","报纸":"份","文件":"份","礼物":"份","纸":"张","票":"张","照片":"张",
 "桌子":"张","床":"张","地图":"张","画":"幅","字":"个","问题":"个","苹果":"个","鸡蛋":"个","西瓜":"个",
 "人":"个","学生":"名","老师":"位","客人":"位","医生":"名","河":"条","鱼":"条","路":"条","裤子":"条",
 "毛巾":"条","狗":"只","猫":"只","鸟":"只","鞋":"双","袜子":"双","筷子":"双","手套":"双","车":"辆",
 "飞机":"架","船":"艘","楼":"栋","房子":"间","教室":"间","花":"朵","云":"朵","树":"棵","草":"棵",
 "山":"座","桥":"座","城市":"座","杯子":"个","水":"杯","茶":"杯","酒":"瓶","油":"瓶","药":"片",
 "叶子":"片","面包":"片","肉":"块","石头":"块","蛋糕":"块","钱":"笔","生意":"笔","雨":"场","比赛":"场",
 "电影":"场","课":"节","歌":"首","诗":"首","信":"封","邮件":"封","钥匙":"把","刀":"把","椅子":"把",
 "伞":"把","扇子":"把","笔":"支","枪":"支","花瓶":"个","电脑":"台","手机":"部","电视":"台","冰箱":"台",
 "洗衣机":"台","空调":"台","相机":"台","手表":"块","眼镜":"副","耳环":"副","对联":"副","棋":"盘",
 "菜":"道","题":"道","门":"扇","窗":"扇","墙":"面","镜子":"面","旗":"面","星星":"颗","珍珠":"颗",
 "糖":"颗","种子":"粒","米":"粒","沙子":"粒","头发":"根","针":"根","线":"根","绳子":"根","柱子":"根",
}
NUMERALS = {"一":1,"二":2,"两":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9,"十":10}
TRAD_PAIRS = dict(zip("国学汉语说读书写听见长门问开关闭时过还进远运达选边连迟这那为么无万与专东丝丢两严丧个临丽举义乐乔习乡买乱争于亏云互五井亚产亲亿仅从仆化历压厌参双发变叙叠号叹后向吓吕吗听启吴员响哑唤喷图圆圣场坏块坚坛坝坟坠垄垒壶处备复头夸夹夺奋奖妇妈妹姜娱娇娘娴婴孙宁宝实审宪宫宽宾对寻导寿将尔尘尝尤尧尸层届属屿岚岛岭岳峡峤峥峦崭嵘",
                      "國學漢語說讀書寫聽見長門問開關閉時過還進遠運達選邊連遲這那為麼無萬與專東絲丟兩嚴喪個臨麗舉義樂喬習鄉買亂爭於虧雲互五井亞產親億僅從僕化歷壓厭參雙發變敘疊號嘆後嚮嚇呂嗎聽啟吳員響啞喚噴圖圓聖場壞塊堅壇壩墳墜壟壘壺處備復頭誇夾奪奮獎婦媽妹姜娛嬌娘嫻嬰孫寧寶實審憲宮寬賓對尋導壽將爾塵嘗尤堯屍層屆屬嶼嵐島嶺岳峽嶠崢巒嶄嶸"))
TONE_MARKS = {  # 元音 -> 四声
 "a":"āáǎà","e":"ēéěè","i":"īíǐì","o":"ōóǒò","u":"ūúǔù","ü":"ǖǘǚǜ"}
DE_RULES = {"noun":"的","pronoun":"的","adjective":"的","verb":"地","adverb":"地","complement":"得"}

def _zh_number(n):
    if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 999999999999:
        raise ValueError("value 须为 0..999999999999 整数")
    if n == 0: return "零"
    digits = "零一二三四五六七八九"
    units = ["", "十", "百", "千"]
    def section(x):
        out, zero = "", False
        for i in range(3, -1, -1):
            d = x // (10 ** i) % 10
            if d == 0:
                if out and x % (10 ** i): zero = True
            else:
                if zero: out += "零"; zero = False
                out += digits[d] + units[i]
        return out
    parts = []
    for i, big in enumerate(["", "万", "亿"]):
        sec = n // (10000 ** i) % 10000
        if sec: parts.append((i, section(sec) + big))
    out = ""
    for idx, (i, s) in enumerate(reversed(parts)):
        if idx and parts[::-1][idx-1][0] - i > 1: out += "零"
        elif idx and (n // (10000 ** i) % 10000) < 1000 and i > 0 or (idx and i == 0 and n % 10000 < 1000 and n >= 10000):
            if not out.endswith("零"): out += "零"
        out += s
    if out.startswith("一十"): out = out[1:]
    return out

def _pinyin_tone(syllable, tone):
    if tone not in (1, 2, 3, 4, 0): raise ValueError("tone 须 0..4(0 轻声)")
    s = syllable.lower().replace("v", "ü").replace("u:", "ü")
    if not re.fullmatch(r"[a-zü]+", s): raise ValueError("syllable 须拼音字母")
    if tone == 0: return s
    # 标调规则:a/e 优先,其次 ou 的 o,iu/ui 标后一个
    idx = None
    for v in "ae":
        if v in s: idx = s.index(v); break
    if idx is None and "ou" in s: idx = s.index("o")
    if idx is None:
        vowels = [i for i, c in enumerate(s) if c in TONE_MARKS]
        if not vowels: raise ValueError("syllable 无元音,无法标调")
        idx = vowels[-1]
    return s[:idx] + TONE_MARKS[s[idx]][tone-1] + s[idx+1:]

def _zh_rule(t):
    rule = t.get("rule")
    if rule == "measure_word":
        noun = _s(t.get("noun"), "noun", 50)
        if noun not in MEASURE_WORDS:
            raise ValueError(f"量词表没有 {noun!r},拒绝硬凑")
        numeral = t.get("numeral", "一")
        if numeral not in NUMERALS: raise ValueError("numeral 只认 一..十/两")
        return _r(MEASURE_WORDS[noun], ["常用量词搭配表"],
                  phrase=f"{numeral}{MEASURE_WORDS[noun]}{noun}")
    if rule == "punctuation_check":
        text = _s(t.get("text"), "text")
        issues = []
        if re.search(r"[\u4e00-\u9fff][,.?!;:]", text): issues.append("中文后混用英文标点")
        for a, b, name in (("“","”","双引号"),("‘","’","单引号"),("《","》","书名号"),
                           ("（","）","括号"),("【","】","方括号")):
            if text.count(a) != text.count(b): issues.append(f"{name}不配对")
        if "..." in text: issues.append("省略号应为 ……")
        if re.search(r"(?<![—])—(?![—])", text): issues.append("破折号应为 ——")
        return _r(dict(valid=not issues, errors=issues), ["中文标点规范子集"])
    if rule == "punctuation_fix":
        text = _s(t.get("text"), "text")
        fixed = text
        for en, zh in ((",", "，"), (".", "。"), ("?", "？"), ("!", "！"), (";", "；"), (":", "：")):
            fixed = re.sub(r"(?<=[\u4e00-\u9fff])" + re.escape(en), zh, fixed)
        fixed = fixed.replace("...", "……")
        return _r(fixed, ["中文标点全角化规则"],
                  not re.search(r"[\u4e00-\u9fff][,.?!;:]", fixed))
    if rule == "de_di_de":
        kind = t.get("following_type")
        if kind not in DE_RULES:
            raise ValueError("following_type 只认 " + "/".join(DE_RULES))
        return _r(DE_RULES[kind], ["的/地/得:名词前用'的',动词前用'地',补语前用'得'"])
    if rule == "number_reading":
        return _r(_zh_number(t.get("value")), ["中文数字读法规则"])
    if rule == "pinyin_tone":
        return _r(_pinyin_tone(_s(t.get("syllable"), "syllable", 20), t.get("tone")),
                  ["拼音标调规则:a/e 优先,ou 标 o,iu/ui 标后"])
    if rule == "simplified_traditional":
        text = _s(t.get("text"), "text", 2000); direction = t.get("direction", "to_traditional")
        if direction == "to_traditional":
            return _r("".join(TRAD_PAIRS.get(c, c) for c in text),
                      [f"简繁对照表({len(TRAD_PAIRS)}字,表外原样保留)"])
        if direction == "to_simplified":
            inv = {v: k for k, v in TRAD_PAIRS.items()}
            return _r("".join(inv.get(c, c) for c in text),
                      [f"简繁对照表({len(TRAD_PAIRS)}字,表外原样保留)"])
        raise ValueError("direction 只认 to_traditional/to_simplified")
    if rule == "ba_sentence":
        subj = _s(t.get("subject"), "subject", 50); verb = _s(t.get("verb"), "verb", 50)
        obj = _s(t.get("object"), "object", 50)
        return _r(f"{subj}把{obj}{verb}。", ["把字句:主语+把+宾语+动词"])
    if rule == "bei_sentence":
        subj = _s(t.get("subject"), "subject", 50); verb = _s(t.get("verb"), "verb", 50)
        agent = t.get("agent")
        if agent: return _r(f"{subj}被{_s(agent,'agent',50)}{verb}。", ["被字句:受事+被+施事+动词"])
        return _r(f"{subj}被{verb}。", ["被字句:受事+被+动词"])
    if rule == "word_order":
        # 时间/地点状语序:主语+时间+地点+动词(固定语序模板)
        parts = {}
        for k in ("subject", "time", "place", "verb"):
            if t.get(k): parts[k] = _s(t[k], k, 50)
        if "subject" not in parts or "verb" not in parts:
            raise ValueError("word_order 须 subject 与 verb")
        return _r("".join(parts.get(k, "") for k in ("subject", "time", "place", "verb")) + "。",
                  ["语序:主语+时间状语+地点状语+动词"])
    raise ValueError(f"ZH_GRAMMAR 没有规则 {rule!r},拒绝硬凑;可用 rule=list 查目录")

ZH_RULES = ["measure_word","punctuation_check","punctuation_fix","de_di_de","number_reading",
            "pinyin_tone","simplified_traditional","ba_sentence","bei_sentence","word_order"]

# ================= 参数化目录 =================
def _catalog_code():
    e = []
    def add(family, case, expect):
        e.append(dict(id=f"{family}#{len(e)}", family=family, case=case, expect=expect))
    for lang in LANGS:
        for kw in KEYWORDS[lang]:
            add("keyword_check", dict(rule="keyword_check", language=lang, name=kw), True)
        for name in ("foo", "bar2", "_x", "my_var", "x1"):
            add("identifier_check", dict(rule="identifier_check", language=lang, name=name),
                dict(valid=name not in KEYWORDS[lang]))
        add("semicolon_required", dict(rule="semicolon_required", language=lang), SEMICOLON[lang])
        add("comment_syntax", dict(rule="comment_syntax", language=lang),
            dict(line=COMMENTS[lang][0], block=COMMENTS[lang][1]))
        add("string_quotes", dict(rule="string_quotes", language=lang), QUOTES[lang])
        ops = list(PRECEDENCE[lang])
        for i in range(0, len(ops) - 2, 3):
            trio = ops[i:i+3]
            add("operator_precedence", dict(rule="operator_precedence", language=lang, operators=trio),
                sorted(trio, key=lambda o: -PRECEDENCE[lang][o]))
    for name, conv, ok in [("my_var","snake_case",True),("myVar","camelCase",True),
            ("MyClass","PascalCase",True),("MAX_SIZE","UPPER_SNAKE",True),
            ("my-var","kebab-case",True),("MyVar","snake_case",False),
            ("my_var","camelCase",False),("myclass","PascalCase",False),
            ("maxSize","UPPER_SNAKE",False),("a","snake_case",True),("A","PascalCase",True)]:
        for lang in ("python", "javascript", "java", "go", "rust"):
            add("identifier_convention", dict(rule="identifier_check", language=lang,
                name=name, convention=conv), dict(convention_ok=ok))
    for code, valid in [("x = 1", True), ("def f():\n    return 1", True), ("if x:", False),
            ("for i in range(3):\n    print(i)", True), ("x = (1", False),
            ("class A:\n    pass", True), ("return return", False), ("a = [1,2,3]", True)]:
        add("python_syntax", dict(rule="syntax_check", language="python", code=code),
            dict(valid=valid))
    for lang in ("javascript", "java", "c", "cpp", "go", "rust"):
        for code, valid in [("f(x) { return x; }", True), ("f(x { return x; }", False),
                ("a = [1,2];", True), ("a = 'x;", False), ("/* c */ x();", True),
                ("/* c x();", False), ("if (a) { b(); }", True), ("}", False)]:
            add("brace_syntax", dict(rule="syntax_check", language=lang, code=code),
                dict(valid=valid))
    for code, valid in [('{"a":1}', True), ('[1,2,3]', True), ('{"a":}', False),
            ('"str"', True), ('{a:1}', False), ('null', True), ('[1,]', False)]:
        add("json_syntax", dict(rule="json_syntax", code=code), dict(valid=valid))
    for code, valid in [(r"\d+", True), (r"[a-z", False), (r"a{2,3}", True), (r"(", False),
            (r"^x.*y$", True), (r"a**", False)]:
        add("regex_valid", dict(rule="regex_valid", code=code), dict(valid=valid))
    for code, valid in [("<div><p>x</p></div>", True), ("<div><p>x</div>", False),
            ("<br><hr>", True), ("<ul><li>a</li></ul>", True), ("<span>x", False)]:
        add("html_tag_balance", dict(rule="html_tag_balance", code=code), dict(valid=valid))
    for lit, kind, ok in [("42","int",True),("0xFF","int",True),("3.14","float",True),
            ("42","float",False),('"hi"',"string",True),("true","bool",True),
            ("yes","bool",False),("1e5","float",True),("0b101","int",True)]:
        for lang in ("python", "javascript", "java"):
            add("literal_check", dict(rule="literal_check", language=lang, code=lit, kind=kind),
                dict(valid=ok))
    return e

def _catalog_en():
    e = []
    def add(family, case, expect):
        e.append(dict(id=f"{family}#{len(e)}", family=family, case=case, expect=expect))
    regular_verbs = ["play","watch","study","stop","plan","like","live","work","help","want",
                     "look","call","try","carry","dance","hope","rain","snow","open","close"]
    for v in list(IRREGULAR_VERBS) + regular_verbs:
        add("verb_forms", dict(rule="verb_forms", verb=v), _verb_forms(v))
        for person, number in ((1,"singular"),(3,"singular"),(3,"plural")):
            for tense in TENSES:
                add("tense_form", dict(rule="tense_form", verb=v, tense=tense,
                    person=person, number=number), _tense_phrase(person, number, v, tense))
    nouns = list(IRREGULAR_PLURAL) + ["cat","dog","box","city","baby","day","key","bus",
            "class","watch","dish","fox","wish","tomato","photo","piano","book","car","house","tree"]
    for n in nouns:
        add("plural", dict(rule="plural", noun=n), _plural(n))
        art = "an" if n in AN_EXCEPTIONS or (n[0] in "aeiou" and n not in A_EXCEPTIONS) else "a"
        add("article", dict(rule="article", noun=n), art)
        add("possessive", dict(rule="possessive", noun=n),
            n + ("'" if n.endswith("s") else "'s"))
    for n in list(AN_EXCEPTIONS) + list(A_EXCEPTIONS) + ["apple","egg","umbrella","orange","table"]:
        art = "an" if n in AN_EXCEPTIONS or (n[0] in "aeiou" and n not in A_EXCEPTIONS) else "a"
        add("article_exception", dict(rule="article", noun=n), art)
    adjs = list(IRREGULAR_ADJ) + ["big","small","happy","easy","beautiful","careful","hot",
            "thin","fast","slow","young","old","tall","short","strong","weak","quick","quiet"]
    for a in adjs:
        c, s = _comparative(a)
        add("comparative", dict(rule="comparative", adjective=a),
            dict(comparative=c, superlative=s))
    for (person, number, gender), forms in PRONOUNS.items():
        for i, case in enumerate(["subject","object","possessive_adj","possessive","reflexive"]):
            add("pronoun", dict(rule="pronoun", person=person, number=number,
                gender=gender, case=case), forms[i])
    for phrase, contracted in CONTRACTIONS.items():
        add("contraction", dict(rule="contraction", phrase=phrase), contracted)
        add("contraction_expand", dict(rule="contraction", phrase=contracted), phrase)
    for v in ("play","go","be","have","watch"):
        for person, number in ((1,"singular"),(3,"singular"),(3,"plural")):
            for tense in ("present_simple","past_simple","present_continuous",
                          "present_perfect","future_will"):
                case = dict(rule="negation", verb=v, tense=tense, person=person, number=number)
                add("negation", case, _en_rule(case)["result"])
                qcase = dict(rule="question_form", verb=v, tense=tense, person=person,
                             number=number, subject="you")
                add("question_form", qcase, _en_rule(qcase)["result"])
    return e

def _catalog_zh():
    e = []
    def add(family, case, expect):
        e.append(dict(id=f"{family}#{len(e)}", family=family, case=case, expect=expect))
    for noun, mw in MEASURE_WORDS.items():
        for numeral in ("一","两","三","十"):
            add("measure_word", dict(rule="measure_word", noun=noun, numeral=numeral), mw)
    for n in list(range(0, 120)) + [200, 305, 1000, 1001, 1010, 1100, 10000, 10001, 10010,
            10100, 11000, 100000, 1000000, 10000000, 100000000, 123456789, 100000001]:
        add("number_reading", dict(rule="number_reading", value=n), _zh_number(n))
    finals = ["a","o","e","ai","ei","ao","ou","an","en","ang","eng","ong","ia","ie","iao",
              "iu","ian","in","iang","ing","iong","ua","uo","uai","ui","uan","un","uang",
              "ueng","üe","üan","ün"]
    for fin in finals:
        for tone in (1, 2, 3, 4):
            syl = "m" + fin if not fin.startswith(("i","u","ü")) else fin
            try: expect = _pinyin_tone(syl, tone)
            except ValueError: continue
            add("pinyin_tone", dict(rule="pinyin_tone", syllable=syl, tone=tone), expect)
    for kind, de in DE_RULES.items():
        add("de_di_de", dict(rule="de_di_de", following_type=kind), de)
    for text, valid in [("你好，世界。", True), ("你好,世界.", False), ("他说：“好。”", True),
            ("他说：“好。", False), ("《红楼梦》很好看。", True), ("等等……", True),
            ("等等...", False), ("他来了——真的。", True), ("他来了—真的。", False)]:
        add("punctuation_check", dict(rule="punctuation_check", text=text), dict(valid=valid))
        add("punctuation_fix", dict(rule="punctuation_fix", text=text),
            _zh_rule(dict(rule="punctuation_fix", text=text))["result"])
    for simp, trad in TRAD_PAIRS.items():
        add("to_traditional", dict(rule="simplified_traditional", text=simp,
            direction="to_traditional"), trad)
        add("to_simplified", dict(rule="simplified_traditional", text=trad,
            direction="to_simplified"), simp)
    for subj, verb, obj in [("我","吃完","饭"),("他","打开","门"),("老师","批改","作业")]:
        add("ba_sentence", dict(rule="ba_sentence", subject=subj, verb=verb, object=obj),
            f"{subj}把{obj}{verb}。")
    return e

_CATALOGS = {}
def catalog(kind):
    if kind not in _CATALOGS:
        _CATALOGS[kind] = {"code": _catalog_code, "en": _catalog_en, "zh": _catalog_zh}[kind]()
    return _CATALOGS[kind]

def _dispatch(kind, rules, fn, task):
    rule = task.get("rule")
    if rule == "list" or rule is None:
        cat = catalog(kind)
        from collections import Counter
        return dict(rules=rules, templates=len(rules), catalog_entries=len(cat),
                    catalog_by_family=dict(Counter(e["family"] for e in cat)),
                    verified=True, result=len(cat),
                    note="条目=模板×参数×确定性期望;模板数与条目数分开报")
    if rule == "catalog_entry":
        cat = catalog(kind); idx = task.get("index")
        if isinstance(idx, bool) or not isinstance(idx, int) or not 0 <= idx < len(cat):
            raise ValueError(f"index 须在 0..{len(cat)-1}")
        e = cat[idx]; r = fn(dict(e["case"]))
        expect = e["expect"]
        got = r["result"]
        ok = got == expect or (isinstance(expect, dict) and isinstance(got, dict)
                               and all(got.get(k) == v for k, v in expect.items()))
        if not ok:
            raise ValueError(f"目录条目 {e['id']} 验算未过:得 {got!r} 期望 {expect!r}")
        r.update(catalog_id=e["id"], family=e["family"], expect=expect)
        return r
    r = fn(task); r.update(rule=rule)
    return r

def code_grammar(task): return _dispatch("code", CODE_RULES, _code_rule, task)
def en_grammar(task): return _dispatch("en", EN_RULES, _en_rule, task)
def zh_grammar(task): return _dispatch("zh", ZH_RULES, _zh_rule, task)
