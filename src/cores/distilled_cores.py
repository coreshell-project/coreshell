"""蒸馏核首实例（provenance=distilled，已登记 registry 第 53 核 DISTILL_SIN）。

学生 MLP h=8（33 参数），只用教师 MLP h=64（257 参数）在无标签
迁移集上的软输出（T=2）训出，从不见硬标签。教师是合成规则训的
大 MLP、不是大模型——本核验蒸馏管线与入库口径，不冒充大模型蒸馏。
近似核不承诺满分：域内与教师一致率、分布外掉幅由
check_distilled_core.py 实测报数；低置信（|p-0.5|<0.1）弃权返回
label=None，不猜。域 [-2,2]^2 外抛 ValueError 明说。
2026-12-26 已接 ab_hub DISTILL_SIN 路由（source=distilled_core，
core=code/genome/compiled 拒绝，verified=None 不冒充验过，
不进 exact/calc profile）；低置信弃权经中枢返回 label=None。
"""
import json
import os

import numpy as np

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "distilled_weights.json")
with open(_PATH) as f:
    _DATA = json.load(f)
META = _DATA["meta"]
_TEACHER = [np.array(x) for x in _DATA["teacher"]]
_STUDENT = [np.array(x) for x in _DATA["student"]]
PROVENANCE = "distilled"
DOMAIN = "二维点 [-2,2]^2;输出类别概率,低置信弃权,域外拒绝"
ABSTAIN_MARGIN = 0.1


def _proba(p, X):
    h = np.tanh(X @ p[0] + p[1])
    z = (h @ p[2] + p[3])[:, 0]
    return 1 / (1 + np.exp(-z))


def student_proba_raw(X):
    """无域检查的前向，仅供 check 测分布外表现；正式调用走 predict。"""
    return _proba(_STUDENT, np.asarray(X, dtype=float))


def teacher_proba_raw(X):
    """教师前向，仅供 check 算一致率；不对外提供服务。"""
    return _proba(_TEACHER, np.asarray(X, dtype=float))


def predict(x, y):
    """返回 (label, prob)：label 0/1，低置信弃权为 None。域外 ValueError。"""
    for v in (x, y):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"输入须为数值,收到 {v!r}")
        if not (-2.0 <= v <= 2.0):
            raise ValueError(f"域外输入 {v!r},域为 [-2,2]^2")
    p = float(student_proba_raw([[x, y]])[0])
    if abs(p - 0.5) < ABSTAIN_MARGIN:
        return None, p
    return (1 if p > 0.5 else 0), p
