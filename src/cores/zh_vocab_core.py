"""ZH_VOCAB 中文词汇查表核:jieba 词典(MIT)349,046 词,词频+词性。
查词/词频排名/成语判定/分词(最大词频 DP)/前缀检索。表外拒绝不猜。
词表文件 zh_vocab.txt.gz,许可见 zh_vocab.LICENSE.txt。"""
import gzip, math, os

_HERE = os.path.dirname(os.path.abspath(__file__))
_WORDS = None
_TOTAL = 0
_RANK = None

def _load():
    global _WORDS, _TOTAL, _RANK
    if _WORDS is not None:
        return _WORDS
    words = {}
    with gzip.open(os.path.join(_HERE, "zh_vocab.txt.gz"), "rt", encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split(" ")
            if len(p) != 3:
                continue
            w, freq, pos = p
            try:
                freq = int(freq)
            except ValueError:
                continue
            if w not in words or freq > words[w][0]:
                words[w] = (freq, pos)
    _WORDS = words
    _TOTAL = sum(v[0] for v in words.values())
    _RANK = {w: i + 1 for i, (w, _) in enumerate(
        sorted(words.items(), key=lambda kv: -kv[1][0]))}
    return words

def _r(result, **extra):
    d = dict(result=result, verified=True,
             premises_checked=["词表内查得(jieba MIT 词典)"])
    d.update(extra)
    return d

def _segment(text):
    words = _load()
    n = len(text)
    # DP 最大 log 词频分词,未登录字单字切分并标注
    best = [(-1e18, -1)] * (n + 1)
    best[0] = (0.0, -1)
    log_total = math.log(_TOTAL)
    for i in range(n):
        if best[i][0] == -1e18:
            continue
        # 单字兜底
        cand = best[i][0] - 20.0
        if cand > best[i + 1][0]:
            best[i + 1] = (cand, i)
        for j in range(i + 1, min(n, i + 8) + 1):
            w = text[i:j]
            if w in words:
                cand = best[i][0] + math.log(words[w][0]) - log_total
                if cand > best[j][0]:
                    best[j] = (cand, i)
    seg, i = [], n
    while i > 0:
        prev = best[i][1]
        if prev < 0:
            prev = i - 1
        seg.append(text[prev:i])
        i = prev
    seg.reverse()
    return seg

def zh_vocab(task):
    if not isinstance(task, dict):
        raise ValueError("task 须为 dict")
    rule = task.get("rule") or task.get("op_rule") or "lookup"
    words = _load()
    if rule == "list":
        idioms = sum(1 for v in words.values() if v[1] == "i")
        return _r(dict(vocab_size=len(words), idiom_count=idioms,
                       source="jieba dict.txt (MIT)",
                       rules=["lookup", "segment", "idiom_check",
                              "prefix", "top", "list"]))
    if rule == "lookup":
        w = task.get("word")
        if not isinstance(w, str) or not w:
            raise ValueError("word 须为非空字符串")
        if w not in words:
            raise ValueError(f"词表外:{w},拒绝猜测")
        freq, pos = words[w]
        return _r(dict(word=w, freq=freq, pos=pos, rank=_RANK[w],
                       is_idiom=(pos == "i")))
    if rule == "idiom_check":
        w = task.get("word")
        if not isinstance(w, str) or not w:
            raise ValueError("word 须为非空字符串")
        if w not in words:
            raise ValueError(f"词表外:{w},拒绝猜测")
        freq, pos = words[w]
        return _r(dict(word=w, is_idiom=(pos == "i"), pos=pos, freq=freq))
    if rule == "segment":
        text = task.get("text")
        if not isinstance(text, str) or not text or len(text) > 500:
            raise ValueError("text 须为 1-500 字字符串")
        seg = _segment(text)
        return _r(dict(text=text, segments=seg,
                       unknown=[s for s in seg if s not in words]))
    if rule == "prefix":
        p = task.get("prefix")
        if not isinstance(p, str) or not p:
            raise ValueError("prefix 须为非空字符串")
        limit = task.get("limit", 20)
        if not isinstance(limit, int) or not (1 <= limit <= 200):
            raise ValueError("limit 须为 1-200 整数")
        hits = [(w, v[0], v[1]) for w, v in words.items() if w.startswith(p)]
        if not hits:
            raise ValueError(f"无此前缀词:{p}")
        hits.sort(key=lambda x: -x[1])
        return _r(dict(prefix=p, total=len(hits),
                       words=[dict(word=w, freq=f, pos=pos)
                              for w, f, pos in hits[:limit]]))
    if rule == "top":
        limit = task.get("limit", 20)
        if not isinstance(limit, int) or not (1 <= limit <= 500):
            raise ValueError("limit 须为 1-500 整数")
        pos_filter = task.get("pos")
        items = [(w, v[0], v[1]) for w, v in words.items()
                 if pos_filter is None or v[1] == pos_filter]
        if not items:
            raise ValueError(f"无此词性:{pos_filter}")
        items.sort(key=lambda x: -x[1])
        return _r(dict(pos=pos_filter, total=len(items),
                       words=[dict(word=w, freq=f, pos=pos)
                              for w, f, pos in items[:limit]]))
    raise ValueError(f"未知 rule:{rule}")
