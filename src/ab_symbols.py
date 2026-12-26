#!/usr/bin/env python3
"""AB 基础符号层: Unicode码点ID编解码 + 任务生成。
清单 ab_symbols.json (233个ID)。这是中枢翻译层,不是AB已学会:
AB学会与否看 loop_ab71_symbols.py 进化后的exact实测。
用法: python3 ab_symbols.py encode "Hello, 世界"  (汉字暂不在清单,报未知)
      python3 ab_symbols.py demo
"""
import json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = json.load(open(os.path.join(HERE, "ab_symbols.json")))
SYMBOLS = DATA["symbols"]
BY_CHAR = {s["char"]: s for s in SYMBOLS}
VOCAB = len(SYMBOLS)
PAD, BOS, EOS = VOCAB, VOCAB + 1, VOCAB + 2
VOCAB_ALL = VOCAB + 3

def encode(text):
    """文本->ID列表。贪心匹配多字符单位(tʃ/dʒ/双元音),未知字符报错不猜。"""
    ids, i, unknown = [], 0, []
    while i < len(text):
        two = text[i:i+2]
        if two in BY_CHAR:
            ids.append(BY_CHAR[two]["id"]); i += 2
        elif text[i] in BY_CHAR:
            ids.append(BY_CHAR[text[i]]["id"]); i += 1
        elif text[i] == " ":
            i += 1
        else:
            unknown.append(text[i]); i += 1
    if unknown:
        raise ValueError(f"清单外字符 {unknown}，基础符号层暂不收，拒绝猜测")
    return ids

def decode(ids):
    return "".join(SYMBOLS[i]["char"] for i in ids if i < VOCAB)

def _ids_of(category):
    return [s["id"] for s in SYMBOLS if category in s["categories"]]

TONE_STRIP = {}
for src, dst in [("āáǎà", "a"), ("ēéěè", "e"), ("īíǐì", "i"),
                 ("ōóǒò", "o"), ("ūúǔù", "u"), ("ǖǘǚǜü", "ü")]:
    for c in src:
        TONE_STRIP[BY_CHAR[c]["id"]] = BY_CHAR[dst]["id"] \
            if dst in BY_CHAR else BY_CHAR["ü"]["id"]

def make_task(task, rng, n, lengths=(3, 4, 5)):
    """返回 X_ids (n,T), Y_ids (n,T), M (n,T)。T=16固定:
    输入段+分隔BOS+输出段。任务全是符号->符号,离散exact判分。"""
    T = 16
    X = np.full((n, T), PAD); Y = np.full((n, T), PAD)
    M = np.zeros((n, T))
    lower, upper = _ids_of("letter_lower"), _ids_of("letter_upper")
    tone = list(TONE_STRIP.keys())
    for i in range(n):
        L = int(lengths[rng.integers(len(lengths))])
        if task == "SYM_COPY":      # 带重复复制(旧COPY重复拒绝须治)
            src = rng.integers(0, VOCAB, L).tolist()
            dst = list(src)
        elif task == "SYM_CASE_UP":
            src = [lower[j] for j in rng.integers(0, 26, L)]
            dst = [upper[lower.index(s)] for s in src]
        elif task == "SYM_CASE_LOW":
            src = [upper[j] for j in rng.integers(0, 26, L)]
            dst = [lower[upper.index(s)] for s in src]
        elif task == "SYM_TONE_STRIP":  # 拼音去声调 ā->a
            src = [tone[j] for j in rng.integers(0, len(tone), L)]
            dst = [TONE_STRIP[s] for s in src]
        elif task == "SYM_NEXT":    # 字母表下一位 z->a
            src = [lower[j] for j in rng.integers(0, 26, L)]
            dst = [lower[(lower.index(s) + 1) % 26] for s in src]
        else:
            raise ValueError(task)
        X[i, :L] = src; X[i, L] = BOS
        X[i, L+1:L+1+L] = dst  # 教师强制占位,输出位读上一位
        Y[i, L:L+L] = dst; M[i, L:L+L] = 1
    return X, Y, M

TASKS = ["SYM_COPY", "SYM_CASE_UP", "SYM_CASE_LOW",
         "SYM_TONE_STRIP", "SYM_NEXT"]

if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "encode":
        ids = encode(sys.argv[2])
        print(ids); print(decode(ids))
    else:
        for text in ["Hello", "a+b=√π", "tʃəʊ", "āáǎà", "㇐㇑㇒㇏"]:
            ids = encode(text)
            print(text, ids, "->", decode(ids))
        rng = np.random.default_rng(0)
        for task in TASKS:
            X, Y, M = make_task(task, rng, 2, lengths=(5,))
            print(task, decode(X[0, :5].tolist()), "=>",
                  decode(Y[0, 5:10].tolist()))
        try:
            encode("世界")
        except ValueError as e:
            print("未知拒绝:", e)
