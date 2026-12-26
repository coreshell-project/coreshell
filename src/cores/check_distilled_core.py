"""蒸馏核入库验证（PROTOCOL 第8节：报与教师一致率和分布外表现）。

预注册线（训前定，试训原型同规格先量过量级）：
  域内留出 4000 点学生-教师硬决策一致率 >= 0.985
  学生对真规则准确率 >= 教师 - 0.01
  分布外（2<max|x|<=3.5）一致率如实报，须 < 域内（掉幅真实存在）
    且 >= 0.90（不是塌掉）
  弃权带 |p-0.5|<0.1：答了的准确率 > 全体准确率，弃权率 < 0.10
  参数压缩 >= 5 倍；域外/非数值拒绝；权重哈希与元数据一致。
"""
import hashlib
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "distilled_weights.json")):
    print("SKIP distilled check: trained weights not in open edition; run train_distilled_core.py to regenerate")
    sys.exit(0)
import distilled_cores as dc
from train_distilled_core import rule

fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

rng = np.random.default_rng(999)  # 留出集种子与训练不同
X = rng.uniform(-2, 2, (4000, 2))
y = rule(X)
ps, pt = dc.student_proba_raw(X), dc.teacher_proba_raw(X)
agree = float(np.mean((ps > 0.5) == (pt > 0.5)))
acc_s = float(np.mean((ps > 0.5) == (y > 0.5)))
acc_t = float(np.mean((pt > 0.5) == (y > 0.5)))
print(f"域内: 一致率 {agree:.4f} 学生acc {acc_s:.4f} 教师acc {acc_t:.4f}")
check("域内一致率>=0.985", agree >= 0.985)
check("学生acc>=教师-0.01", acc_s >= acc_t - 0.01)

Xo = rng.uniform(-3.5, 3.5, (12000, 2))
Xo = Xo[np.max(np.abs(Xo), axis=1) > 2][:4000]
yo = rule(Xo)
pso, pto = dc.student_proba_raw(Xo), dc.teacher_proba_raw(Xo)
agree_o = float(np.mean((pso > 0.5) == (pto > 0.5)))
acc_so = float(np.mean((pso > 0.5) == (yo > 0.5)))
print(f"分布外: 一致率 {agree_o:.4f} 学生acc {acc_so:.4f}")
check("分布外一致率<域内(掉幅如实)", agree_o < agree)
check("分布外一致率>=0.90(未塌)", agree_o >= 0.90)

ans = np.abs(ps - 0.5) >= dc.ABSTAIN_MARGIN
acc_ans = float(np.mean((ps[ans] > 0.5) == (y[ans] > 0.5)))
print(f"弃权率 {1-ans.mean():.4f} 答了acc {acc_ans:.4f} 全体acc {acc_s:.4f}")
check("弃权后答了acc>全体acc", acc_ans > acc_s)
check("弃权率<0.10", 1 - ans.mean() < 0.10)

ratio = dc.META["teacher_params"] / dc.META["student_params"]
print(f"参数 {dc.META['student_params']} vs 教师 {dc.META['teacher_params']} = {ratio:.1f}x 压缩")
check("参数压缩>=5x", ratio >= 5)
check("学生硬标签=0(元数据)", dc.META["student_hard_labels_seen"] == 0)

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "distilled_weights.json")) as f:
    data = json.load(f)
blob = json.dumps({"teacher": data["teacher"], "student": data["student"]},
                  sort_keys=True).encode()
check("权重哈希与元数据一致",
      hashlib.sha256(blob).hexdigest() == dc.META["weights_sha256"])

label, p = dc.predict(1.5, -1.5)
check("域内调用返回标签与概率", label in (0, 1) and 0.0 <= p <= 1.0)
# 边界扫描须真有弃权点（弃权不是摆设）
grid = np.array([[a, b] for a in np.linspace(-2, 2, 41)
                 for b in np.linspace(-2, 2, 41)])
pg = dc.student_proba_raw(grid)
check("网格扫描存在弃权点", bool(np.any(np.abs(pg - 0.5) < dc.ABSTAIN_MARGIN)))

for bad in [(2.5, 0), (0, -2.5), ("1", 0), (True, 0)]:
    try:
        dc.predict(*bad)
        check(f"域外拒绝 {bad!r}", False)
    except ValueError:
        check(f"域外拒绝 {bad!r}", True)

total = 13
print(f"\n{total - len(fails)}/{total} 过" if not fails else f"\n失败: {fails}")
sys.exit(1 if fails else 0)
