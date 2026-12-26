#!/usr/bin/env python3
"""ANAGRAM 查表核自检：三词池最长证明/小池已知答案/弃权/域外/暴力对照。"""
import collections
import gzip
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import anagram_core
import ab_hub
ab_hub.LOG = "/tmp/ab_hub_check.log"

fails = []


def chk(name, cond, extra=""):
    print(("PASS" if cond else "FAIL"), name, extra)
    if not cond:
        fails.append(name)


# 词表规模与来源
chk("词表 370079 词", anagram_core.wordlist_size() == 370079,
    str(anagram_core.wordlist_size()))

# 三词池：全量搜证明最长 17、唯一 disproportionates
r = ab_hub.call({"op": "ANAGRAM",
                 "words": ["operation", "permitted", "oppress"]})
chk("三词池 ok+verified+查表标注",
    r["ok"] and r["verified"] is True and r["source"] == "lookup_core"
    and "非基因组" in r["credit"], str(r.get("result")))
chk("三词池最长 disproportionates 17 字母唯一",
    r["result"] == "disproportionates" and r["length"] == 17
    and r["ties_total"] == 1 and r["words"] == ["disproportionates"])
chk("三词池剩余字母 eeempprt", r["leftover"] == "eeempprt", r["leftover"])
chk("结果带词表规模与来源",
    r["wordlist_size"] == 370079 and "Unlicense" in r["wordlist_source"])

# 暴力对照：独立读词表逐词 Counter 筛，三词池最长须一致
pool = collections.Counter("operationpermittedoppress")
with gzip.open(os.path.join(HERE, "anagram_words.txt.gz"), "rt") as f:
    all_words = [w.strip() for w in f if w.strip()]
fits = [w for w in all_words
        if len(w) <= 25 and not (collections.Counter(w) - pool)]
mx = max(map(len, fits))
chk("暴力全量对照三词池最长一致",
    mx == 17 and [w for w in fits if len(w) == mx] == ["disproportionates"],
    f"brute max={mx}")

# 小池已知答案
r = ab_hub.call({"op": "ANAGRAM", "letters": "aelrst", "top_n": 100})
chk("小池 aelrst 最长 6 字母且含 alerts/alters",
    r["length"] == 6 and "alerts" in r["words"] and "alters" in r["words"]
    and r["leftover"] == "", str(r["words"][:5]))
r = ab_hub.call({"op": "ANAGRAM", "words": ["listen"]})
chk("listen 池最长 6 字母含 silent/enlist",
    r["length"] == 6 and "silent" in r["words"] and "enlist" in r["words"])
r = ab_hub.call({"op": "ANAGRAM", "letters": "OPERATION"})
chk("大小写不敏感 operation 池最长 operation",
    r["result"] == "operation" and r["length"] == 9)

# 查无词弃权明说
r = ab_hub.call({"op": "ANAGRAM", "letters": "zzqq"})
chk("查无词弃权 result=None 明说",
    r["ok"] and r["result"] is None and r["abstained"] is True
    and r["words"] == [] and r["length"] == 0)
r = ab_hub.call({"op": "ANAGRAM", "letters": "x"})
chk("单字母池查无词弃权(词表长度>=2)",
    r["ok"] and r["result"] is None and r["abstained"] is True)

# 域外拒绝不猜
for name, task in [
        ("非字母拒绝", {"op": "ANAGRAM", "letters": "abc123"}),
        ("空池拒绝", {"op": "ANAGRAM"}),
        ("空 words 拒绝", {"op": "ANAGRAM", "words": []}),
        ("words 含非字母拒绝", {"op": "ANAGRAM", "words": ["hi!"]}),
        ("超 64 字母拒绝", {"op": "ANAGRAM", "letters": "a" * 65}),
        ("top_n 非法拒绝", {"op": "ANAGRAM", "letters": "abc", "top_n": 0}),
        ("core=genome 拒绝", {"op": "ANAGRAM", "letters": "abc",
                              "core": "genome"}),
        ("core=code 拒绝", {"op": "ANAGRAM", "letters": "abc",
                            "core": "code"}),
        ("profile=calc 不进", {"op": "ANAGRAM", "letters": "abc",
                               "profile": "calc"})]:
    r = ab_hub.call(task)
    chk(name, not r["ok"], str(r.get("error", ""))[:60])

# profile 放行
for prof in ("exact", "text", "full", "research"):
    r = ab_hub.call({"op": "ANAGRAM", "letters": "aelrst", "profile": prof})
    chk(f"profile={prof} 放行", r["ok"] and r["length"] == 6)

# 验算门：超支词与词表外词都拦
chk("验算门拦字母超支", not anagram_core.verify_word(
    "disproportionated", "operationpermittedoppress"))
chk("验算门拦词表外词", not anagram_core.verify_word(
    "zzzzzz", "zzzzzz"))
chk("验算门放行合法词", anagram_core.verify_word(
    "disproportionates", "operationpermittedoppress"))

# 随机池与暴力对照一致（独立实现逐词筛）
rng = random.Random(20261226)
ok_all = True
for _ in range(30):
    n = rng.randint(3, 14)
    letters = "".join(rng.choice("abcdefghijklmnopqrstuvwxyz")
                      for _ in range(n))
    pc = collections.Counter(letters)
    bf = [w for w in all_words
          if len(w) <= n and not (collections.Counter(w) - pc)]
    want_len = max(map(len, bf), default=0)
    want = sorted(w for w in bf if len(w) == want_len)
    got = anagram_core.anagram(letters=letters, top_n=100)
    if got["length"] != want_len or got["ties_total"] != len(want) \
            or got["words"] != want[:100]:
        ok_all = False
        print("MISMATCH", letters, got["length"], want_len,
              got["words"][:3], want[:3])
        break
chk("随机池 30 个与暴力对照一致", ok_all)

# ASK 路由
r = ab_hub.call({"op": "ASK",
                 "q": "用 operation、permitted、oppress 的字母组成最长的英语单词"})
chk("ASK 拼词路由 ANAGRAM 带 answer",
    r.get("route") == "查表层" and "disproportionates" in str(r.get("answer")))
r = ab_hub.call({"op": "ASK", "q": "写一首关于冬天的诗"})
chk("ASK 开放写作仍拒绝", r.get("route") == "不在域内")

print(f"anagram_core {'OK' if not fails else 'FAIL ' + str(fails)}")
sys.exit(1 if fails else 0)
