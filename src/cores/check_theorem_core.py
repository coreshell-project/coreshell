#!/usr/bin/env python3
"""THEOREM 核自检:每条定理正例+前提拒绝+目录。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from theorem_core import theorem, THEOREMS, catalog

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
    ({"theorem": "newton_second", "mass": 2, "acceleration": 3}, 6.0),
    ({"theorem": "ohm_law", "current": 2, "resistance": 5}, 10.0),
    ({"theorem": "wave_speed", "frequency": 50, "wavelength": 2}, 100.0),
    ({"theorem": "ph", "h_concentration": 0.001}, 3.0),
    ({"theorem": "dilution", "c1": 2, "v1": 1, "v2": 4}, 0.5),
    ({"theorem": "half_life", "initial": 80, "time": 10, "half_life": 5}, 20.0),
    ({"theorem": "present_value", "future_value": 121, "rate": 0.1, "periods": 2}, 100.0),
    ({"theorem": "break_even", "fixed_cost": 1000, "price": 50, "variable_cost": 30}, 50.0),
    ({"theorem": "z_score", "x": 115, "mean": 100, "std": 15}, 1.0),
    ({"theorem": "binomial_pmf", "n": 2, "k": 1, "p": 0.5}, 0.5),
    ({"theorem": "correlation", "xs": [1,2,3], "ys": [2,4,6]}, 1.0),
    ({"theorem": "entropy", "probabilities": [0.5, 0.5]}, 1.0),
    ({"theorem": "hamming_distance", "a": "abc", "b": "abd"}, 1),
    ({"theorem": "amdahl", "parallel_fraction": 0.5, "processors": 2}, 1.3333333333333333),
    ({"theorem": "bmi", "weight_kg": 70, "height_m": 1.75}, 22.857142857142858),
    ({"theorem": "gc_content", "sequence": "ACGT"}, 0.5),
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
    {"theorem": "ohm_law", "current": 2, "resistance": 0},
    {"theorem": "ph", "h_concentration": 0},
    {"theorem": "dilution", "c1": 2, "v1": 4, "v2": 1},
    {"theorem": "break_even", "fixed_cost": 100, "price": 30, "variable_cost": 30},
    {"theorem": "entropy", "probabilities": [0.5, 0.4]},
    {"theorem": "gc_content", "sequence": "ACGX"},
    {"theorem": "correlation", "xs": [1,1], "ys": [2,3]},
    {"theorem": "snell_law", "n1": 1.5, "n2": 1.0, "angle_deg": 60},
    {"theorem": "haversine_distance", "lat1": 91, "lon1": 0, "lat2": 0, "lon2": 0},
    {"theorem": "weighted_atomic_mass", "isotope_masses": [35, 37],
     "abundances": [0.5, 0.4]},
    {"theorem": "catalog_entry", "index": 999999},
]
passed = total = 0
for task, expect in CASES:
    total += 1
    r = theorem(task)
    if isinstance(expect, dict):
        ok = r["verified"] and all(abs(r["result"][k] - v) < 1e-9 for k, v in expect.items())
    elif isinstance(expect, float):
        ok = r["verified"] and abs(r["result"] - expect) < 1e-9
    else:
        ok = r["result"] == expect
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
passed += lst["count"] == len(THEOREMS) == 114 and lst["fields"] == {"mathematics":25,"physics":30,"chemistry":20,"economics_finance":6,"statistics":6,"computer_science":6,"biology":4,"geography":17}
total += 1
cat = catalog()
passed += lst["catalog_entries"] == len(cat) and all(
    theorem({"theorem": "catalog_entry", "index": i})["verified"]
    for i in range(len(cat)))
print(f"theorem_core {passed}/{total} (114 formulas, 8 fields, {len(cat)} catalog entries all verified)")
sys.exit(0 if passed == total else 1)
