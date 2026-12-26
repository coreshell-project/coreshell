#!/usr/bin/env python3
"""THEOREM 核自检:每条定理正例+前提拒绝+目录。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from theorem_core import theorem, THEOREMS

CASES = [
    ({"theorem": "pythagoras", "a": 3, "b": 4}, 5.0),
    ({"theorem": "law_of_cosines", "a": 3, "b": 4, "angle_deg": 90}, 5.0),
    ({"theorem": "heron", "a": 3, "b": 4, "c": 5}, 6.0),
    ({"theorem": "quadratic", "a": 1, "b": -5, "c": 6}, [2.0, 3.0]),
    ({"theorem": "arithmetic_sum", "a1": 1, "d": 1, "n": 100}, 5050.0),
    ({"theorem": "geometric_sum", "a1": 1, "r": 2, "n": 10}, 1023.0),
    ({"theorem": "binomial", "n": 10, "k": 3}, 120),
    ({"theorem": "permutation", "n": 5, "k": 2}, 20),
    ({"theorem": "bezout", "a": 30, "b": 18}, 6),
    ({"theorem": "crt", "remainders": [2, 3, 2], "moduli": [3, 5, 7]}, 23),
    ({"theorem": "fermat_little", "a": 2, "p": 7}, 1),
    ({"theorem": "euler_totient", "n": 10}, 4),
    ({"theorem": "distance", "p": [0, 0], "q": [3, 4]}, 5.0),
    ({"theorem": "pythagorean_triple", "m": 2, "n": 1}, [3, 4, 5]),
    ({"theorem": "log_change_base", "x": 8, "base": 2}, 3.0),
]
REJECTS = [
    {"theorem": "pythagoras", "a": -3, "b": 4},
    {"theorem": "heron", "a": 1, "b": 1, "c": 5},
    {"theorem": "quadratic", "a": 0, "b": 1, "c": 1},
    {"theorem": "binomial", "n": 3, "k": 5},
    {"theorem": "crt", "remainders": [1, 2], "moduli": [4, 6]},
    {"theorem": "fermat_little", "a": 2, "p": 9},
    {"theorem": "fermat_little", "a": 7, "p": 7},
    {"theorem": "bayes", "prior": 0.5, "likelihood": 0.9, "evidence": 0.1},
    {"theorem": "log_change_base", "x": 8, "base": 1},
    {"theorem": "nonexistent_theorem"},
    {"theorem": "am_gm", "values": [1, -2]},
]
passed = total = 0
for task, expect in CASES:
    total += 1
    r = theorem(task)
    ok = r["verified"] and abs(r["result"] - expect) < 1e-9 \
        if isinstance(expect, float) else r["result"] == expect
    passed += ok
    if not ok:
        print("FAIL", task, r)
for task in REJECTS:
    total += 1
    try:
        theorem(task); print("FAIL no reject", task)
    except ValueError:
        passed += 1
total += 1
lst = theorem({"theorem": "list"})
passed += lst["count"] == len(THEOREMS) == 25
print(f"theorem_core {passed}/{total} (25 theorems)")
sys.exit(0 if passed == total else 1)
