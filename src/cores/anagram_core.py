#!/usr/bin/env python3
"""ANAGRAM 词表搜索核（provenance=lookup，登记 registry 第 54 核）。

输入字母池（多个单词合并或一串字母），在登记词表里全量搜能用池中
字母组成的词（每字母用量不超过池量），输出最长词与并列词。

保证口径：对登记词表而言 exact——全量搜完才报最长，逐字母验算
用量<=池量且词在词表内。词表外词不承诺（词表没收的词搜不到，
不等于英语里不存在），结果里明标词表规模与来源。

词表：dwyl/english-words words_alpha.txt（The Unlicense），
2026-12-26 取得，过滤小写纯字母、长度>=2、去重排序 370,079 词，
gzip 存 anagram_words.txt.gz，来源与许可全文见
anagram_words.LICENSE.txt。词表广而杂（含生僻词），最长词可能是
生僻词，这是词表口径，不冒充常用词口径。

域：池字母只认 a-z（大小写不敏感），1..64 个字母；含非字母、
空池、超长池拒绝不猜。查无词（池里凑不出词表内长度>=2 的词）
弃权返回 result=None 明说，不编造。
"""
import collections
import gzip
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
WORDLIST_PATH = os.path.join(HERE, "anagram_words.txt.gz")
WORDLIST_SOURCE = ("dwyl/english-words words_alpha.txt (The Unlicense), "
                   "filtered lowercase a-z len>=2, deduplicated")
MAX_POOL = 64
MIN_WORD_LEN = 2

_cache = None


def _load():
    """懒加载词表：按长度降序排好，附 26 位字母掩码做快速剪枝。"""
    global _cache
    if _cache is None:
        with gzip.open(WORDLIST_PATH, "rt", encoding="utf-8") as f:
            words = [w.strip() for w in f if w.strip()]
        entries = []
        for w in words:
            mask = 0
            for ch in w:
                mask |= 1 << (ord(ch) - 97)
            entries.append((w, mask))
        entries.sort(key=lambda e: (-len(e[0]), e[0]))
        _cache = (entries, frozenset(words))
    return _cache


def wordlist_size():
    return len(_load()[1])


def normalize_pool(words=None, letters=None):
    """把 words 列表或 letters 字符串归一成小写字母池字符串。域外抛 ValueError。"""
    parts = []
    if words is not None:
        if not isinstance(words, (list, tuple)) or not words:
            raise ValueError("words 须非空字符串列表")
        for w in words:
            if not isinstance(w, str) or not re.fullmatch(r"[A-Za-z]+", w.strip()):
                raise ValueError(f"words 每项须纯英文字母:{w!r}")
            parts.append(w.strip().lower())
    if letters is not None:
        if not isinstance(letters, str) or not re.fullmatch(r"[A-Za-z]+", letters.strip()):
            raise ValueError("letters 须纯英文字母串")
        parts.append(letters.strip().lower())
    pool = "".join(parts)
    if not pool:
        raise ValueError("字母池为空:给 words 列表或 letters 字符串")
    if len(pool) > MAX_POOL:
        raise ValueError(f"字母池 {len(pool)} 个超上限 {MAX_POOL},拒绝")
    return pool


def verify_word(word, pool):
    """验算门：词在登记词表内且逐字母用量不超过池量。"""
    _, wordset = _load()
    if word not in wordset:
        return False
    return not (collections.Counter(word) - collections.Counter(pool))


def search(pool, top_n=10):
    """全量搜词表，返回最长长度与全部并列词（截断到 top_n 并报总数）。

    按长度降序扫，扫到第一个能拼的词即最长长度，再把同长度的
    并列词收齐就停——更短的词不用看，最长性由全量词表保证。
    """
    if not isinstance(top_n, int) or isinstance(top_n, bool) \
            or not (1 <= top_n <= 100):
        raise ValueError("top_n 须 1..100 整数")
    entries, _ = _load()
    pool_counts = collections.Counter(pool)
    pool_mask = 0
    for ch in pool_counts:
        pool_mask |= 1 << (ord(ch) - 97)
    best_len = 0
    best = []
    for w, mask in entries:
        lw = len(w)
        if lw > len(pool):
            continue
        if best_len and lw < best_len:
            break
        if mask & ~pool_mask:
            continue
        if collections.Counter(w) - pool_counts:
            continue
        best_len = lw
        best.append(w)
    return best_len, best[:top_n], len(best)


def anagram(words=None, letters=None, top_n=10):
    """核入口：返回结果 dict（中枢再包 source/credit/verified）。"""
    pool = normalize_pool(words=words, letters=letters)
    best_len, best, ties_total = search(pool, top_n=top_n)
    pool_counts = collections.Counter(pool)
    if not best:
        return dict(pool=pool, pool_size=len(pool), result=None, words=[],
                    length=0, ties_total=0, leftover=pool,
                    abstained=True, wordlist_size=wordlist_size(),
                    wordlist_source=WORDLIST_SOURCE)
    # 验算门：每个返回词逐字母复核用量与词表成员资格
    for w in best:
        assert verify_word(w, pool), f"验算门拦下 {w}"
    leftover = "".join(sorted((pool_counts - collections.Counter(best[0])).elements()))
    return dict(pool=pool, pool_size=len(pool), result=best[0], words=best,
                length=best_len, ties_total=ties_total, leftover=leftover,
                abstained=False, wordlist_size=wordlist_size(),
                wordlist_source=WORDLIST_SOURCE)


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(anagram(words=sys.argv[1:] or
                             ["operation", "permitted", "oppress"]),
                     ensure_ascii=False, indent=1))
