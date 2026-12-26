"""蒸馏核首实例训练（provenance=distilled）：教师 MLP -> 学生小 MLP。

口径如实：教师是 64 隐藏单元 MLP，训在合成规则
  y = sign(sin(1.8x)+0.6 sin(2.7y)-0.8y+0.3x)（2% 标签噪声）
上，不是大模型。本实例验的是蒸馏管线与入库口径（PROTOCOL 第8节：
报与教师一致率和分布外表现）；真大模型教师等真实宿主/适配器选定后
同管线换教师软输出即可，学生侧代码不变。
学生只看教师在无标签迁移集上的软输出（温度 T=2），从不见硬标签：
train_student 的入参只有 soft 概率，结构上拿不到 y。
确定性：固定种子，numpy 手写 Adam，无外部框架。产物
distilled_weights.json（教师+学生权重与元数据，含权重哈希）。
本地 CPU 数秒；这是写代码冒烟量级，不跑批。
"""
import hashlib
import json
import os

import numpy as np

SEED = 20261226
TEMP = 2.0
TEACHER_H = 64
STUDENT_H = 8
DOMAIN = 2.0  # 输入域 [-2,2]^2


def rule(X):
    return (np.sin(1.8 * X[:, 0]) + 0.6 * np.sin(2.7 * X[:, 1])
            - 0.8 * X[:, 1] + 0.3 * X[:, 0] > 0).astype(float)


def _init(din, h, rng):
    return [rng.normal(0, np.sqrt(2 / din), (din, h)), np.zeros(h),
            rng.normal(0, np.sqrt(2 / h), (h, 1)), np.zeros(1)]


def _fwd(p, X):
    h = np.tanh(X @ p[0] + p[1])
    return (h @ p[2] + p[3])[:, 0], h


def _train(p, X, target_prob, epochs, lr=0.01, wd=1e-4, temp=1.0):
    """BCE on sigmoid(logit/temp) vs target_prob。教师 temp=1 硬标签，
    学生 temp=T 教师软标签，同一优化器。"""
    m = [np.zeros_like(x) for x in p]
    v = [np.zeros_like(x) for x in p]
    n = len(X)
    for ep in range(1, epochs + 1):
        z, h = _fwd(p, X)
        pr = 1 / (1 + np.exp(-z / temp))
        dz = ((pr - target_prob) / temp)[:, None] / n
        g = [None] * 4
        g[2] = h.T @ dz + wd * p[2]
        g[3] = dz.sum(0)
        dh = (dz @ p[2].T) * (1 - h * h)
        g[0] = X.T @ dh + wd * p[0]
        g[1] = dh.sum(0)
        for i in range(4):
            m[i] = 0.9 * m[i] + 0.1 * g[i]
            v[i] = 0.999 * v[i] + 0.001 * g[i] ** 2
            p[i] -= lr * (m[i] / (1 - 0.9 ** ep)) / (
                np.sqrt(v[i] / (1 - 0.999 ** ep)) + 1e-8)
    return p


def train_student(X_transfer, teacher_soft_prob, seed=7):
    """只收迁移集输入与教师软概率，拿不到硬标签。"""
    rng = np.random.default_rng(seed)
    return _train(_init(2, STUDENT_H, rng), X_transfer,
                  teacher_soft_prob, epochs=1500, temp=TEMP)


def main():
    rng = np.random.default_rng(SEED)
    Xtr = rng.uniform(-DOMAIN, DOMAIN, (3000, 2))
    ytr = rule(Xtr)
    ytr_noisy = np.where(rng.random(len(ytr)) < 0.02, 1 - ytr, ytr)
    teacher = _train(_init(2, TEACHER_H, rng), Xtr, ytr_noisy, epochs=600)

    Xtf = rng.uniform(-DOMAIN, DOMAIN, (6000, 2))  # 无标签迁移集
    ztf, _ = _fwd(teacher, Xtf)
    soft = 1 / (1 + np.exp(-ztf / TEMP))
    student = train_student(Xtf, soft)

    def pack(p):
        return [x.tolist() for x in p]

    blob = json.dumps({"teacher": pack(teacher), "student": pack(student)},
                      sort_keys=True).encode()
    meta = {
        "provenance": "distilled",
        "teacher": "MLP h=64, synthetic rule + 2% label noise (not an LLM)",
        "student": "MLP h=8, trained on teacher soft labels only",
        "temperature": TEMP,
        "transfer_n": int(len(Xtf)),
        "student_hard_labels_seen": 0,
        "domain": [-DOMAIN, DOMAIN],
        "seed": SEED,
        "teacher_params": int(sum(x.size for x in teacher)),
        "student_params": int(sum(x.size for x in student)),
        "weights_sha256": hashlib.sha256(blob).hexdigest(),
    }
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "distilled_weights.json")
    with open(out, "w") as f:
        json.dump({"meta": meta, "teacher": pack(teacher),
                   "student": pack(student)}, f)
    print(json.dumps(meta, ensure_ascii=False, indent=1))
    print("wrote", out)


if __name__ == "__main__":
    main()
