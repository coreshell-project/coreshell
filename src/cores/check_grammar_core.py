#!/usr/bin/env python3
"""语法三核自检:正例+拒绝+三目录全量验算。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grammar_core as g

CASES = [
    (g.code_grammar, {"rule": "syntax_check", "language": "python", "code": "x = 1"},
     {"valid": True}),
    (g.code_grammar, {"rule": "syntax_check", "language": "python", "code": "if x:"},
     {"valid": False}),
    (g.code_grammar, {"rule": "keyword_check", "language": "python", "name": "class"}, True),
    (g.code_grammar, {"rule": "identifier_check", "language": "javascript",
                      "name": "myVar", "convention": "camelCase"}, {"valid": True}),
    (g.en_grammar, {"rule": "verb_forms", "verb": "go"},
     {"base": "go", "past": "went", "participle": "gone", "ing": "going",
      "third_singular": "goes"}),
    (g.en_grammar, {"rule": "tense_form", "verb": "go", "tense": "present_perfect",
                    "person": 3, "number": "singular"}, "has gone"),
    (g.en_grammar, {"rule": "plural", "noun": "child"}, "children"),
    (g.en_grammar, {"rule": "article", "noun": "hour"}, "an"),
    (g.en_grammar, {"rule": "article", "noun": "university"}, "a"),
    (g.zh_grammar, {"rule": "measure_word", "noun": "书", "numeral": "三"}, "本"),
    (g.zh_grammar, {"rule": "number_reading", "value": 101}, "一百零一"),
    (g.zh_grammar, {"rule": "pinyin_tone", "syllable": "ma", "tone": 3}, "mǎ"),
    (g.zh_grammar, {"rule": "punctuation_fix", "text": "你好,世界."}, "你好，世界。"),
]
REJECTS = [
    (g.code_grammar, {"rule": "syntax_check", "language": "cobol", "code": "x"}),
    (g.code_grammar, {"rule": "nope"}),
    (g.code_grammar, {"rule": "operator_precedence", "language": "python",
                      "operators": ["@@"]}),
    (g.en_grammar, {"rule": "tense_form", "verb": "go", "tense": "nope"}),
    (g.en_grammar, {"rule": "contraction", "phrase": "we should not have"}),
    (g.zh_grammar, {"rule": "measure_word", "noun": "量子计算机"}),
    (g.zh_grammar, {"rule": "number_reading", "value": -1}),
    (g.zh_grammar, {"rule": "catalog_entry", "index": 999999}),
]
passed = total = 0
for fn, task, expect in CASES:
    total += 1; r = fn(task); got = r["result"]
    ok = r["verified"] and (got == expect or
         (isinstance(expect, dict) and isinstance(got, dict)
          and all(got.get(k) == v for k, v in expect.items())))
    passed += ok
    if not ok: print("FAIL", task, r)
for fn, task in REJECTS:
    total += 1
    try: fn(task); print("FAIL no reject", task)
    except ValueError: passed += 1
counts = {}
for kind, fn in (("code", g.code_grammar), ("en", g.en_grammar), ("zh", g.zh_grammar)):
    cat = g.catalog(kind); counts[kind] = len(cat)
    total += 1
    ok_all = all(fn({"rule": "catalog_entry", "index": i})["verified"]
                 for i in range(len(cat)))
    passed += ok_all
print(f"grammar_core {passed}/{total} (catalog code={counts['code']} "
      f"en={counts['en']} zh={counts['zh']} all verified)")
sys.exit(0 if passed == total else 1)
