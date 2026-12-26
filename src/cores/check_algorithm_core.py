#!/usr/bin/env python3
"""ALGORITHM 核自检:模板正例+拒绝+目录全量验算。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from algorithm_core import algorithm, catalog, ALGORITHMS

CASES = [
    ({"algorithm": "sort", "values": [3,1,2], "method": "heap"}, [1,2,3]),
    ({"algorithm": "sort", "values": [3,1,2], "method": "shell", "order": "desc"}, [3,2,1]),
    ({"algorithm": "binary_search", "values": [1,2,2,3], "target": 2, "variant": "lower"}, 1),
    ({"algorithm": "dijkstra", "n": 3, "edges": [[0,1,1],[1,2,2],[0,2,5]]}, [0,1,3]),
    ({"algorithm": "knapsack01", "items": [[2,3],[3,4],[4,5]], "capacity": 5}, 7),
    ({"algorithm": "coin_change", "coins": [1,5,10], "amount": 16}, 3),
    ({"algorithm": "lcs", "a": "abcde", "b": "ace"}, 3),
    ({"algorithm": "edit_distance", "a": "kitten", "b": "sitting"}, 3),
    ({"algorithm": "string_match", "text": "ababab", "pattern": "ab"}, [0,2,4]),
    ({"algorithm": "sieve", "n": 10}, [2,3,5,7]),
    ({"algorithm": "modpow", "base": 2, "exponent": 10, "modulus": 1000}, 24),
    ({"algorithm": "catalan", "n": 5}, 42),
]
REJECTS = [
    {"algorithm": "binary_search", "values": [3,1,2], "target": 1},
    {"algorithm": "dijkstra", "n": 2, "edges": [[0,1,-1]]},
    {"algorithm": "topological_sort", "n": 2, "edges": [[0,1],[1,0]]},
    {"algorithm": "mst", "n": 3, "edges": [[0,1,1]]},
    {"algorithm": "coin_change", "coins": [5], "amount": 3},
    {"algorithm": "nonexistent_algo"},
    {"algorithm": "catalog_entry", "index": 999999},
]
passed = total = 0
for task, expect in CASES:
    total += 1; r = algorithm(task)
    ok = r["verified"] and r["result"] == expect; passed += ok
    if not ok: print("FAIL", task, r)
for task in REJECTS:
    total += 1
    try: algorithm(task); print("FAIL no reject", task)
    except ValueError: passed += 1
cat = catalog()
total += 1; passed += len(ALGORITHMS) == 23 and len(cat) == 1454
total += 1
ok_all = all(algorithm({"algorithm": "catalog_entry", "index": i})["verified"] for i in range(len(cat)))
passed += ok_all
print(f"algorithm_core {passed}/{total} (23 templates, {len(cat)} catalog entries all verified)")
sys.exit(0 if passed == total else 1)
