"""编译核首个实例：二进制加法进位（provenance=compiled）。

编译核定义（PROTOCOL 第2节）：大模型把已知算法手写进小模型权重，
域内承诺 100%，入库须验一步转移正确 + 长程执行不漂移。
本核权重全部手写推导、未经训练/进化，功劳标注编译核/非基因组。

算法：逐位全加器，LSB->MSB 循环，状态只有 carry 一位。
  s = a + b + carry            (s in {0,1,2,3})
  sum_bit = s mod 2
  carry'  = 1 if s >= 2 else 0
权重推导：sat(x) = relu(x) - relu(x-1) 是饱和斜坡（x<=0 为 0，x>=1 为 1）。
  f(s,t) = sat(4(s-t)+0.5)，斜坡宽 0.25、居中在半整数阈值 t
  sum_bit = f(s,0.5) - f(s,1.5) + f(s,2.5)
  carry'  = f(s,1.5)
整数 s 离每个斜坡边缘 0.375，输出恰为 0/1，
s 的总扰动 < 0.375 时输出不变——这是可测的噪声裕量，不是口头承诺。
（首版增益2构造 sat(2s-1) 在 s=1 正压拐点、向下扰动即破，
check 实测抓出后改此版；裕量以 check 为准不以推导为准。）
网络形态：输入 [a,b,carry] -> 6 个 relu 隐藏单元（3 个 sat 各 2 个）
-> 输出 [sum_bit, carry']。前向只有矩阵乘 + relu，无 if 分支冒充权重。
状态 carry 每步吸附回 {0,1}（与中枢吸附读出同口径）；其实输出本就
精确 0/1，吸附只是把裕量写明，check 里另测不吸附的连续状态长程漂移。

域：比特串（LSB 在前）元素严格 0/1，长度 >=1，两串不等长高位补 0，
任意长度（循环核的长度泛化靠一步转移正确，不靠训练长度）。
域外抛 ValueError 明说，不猜。2026-12-26 已登记 registry 第 52 核并接
ab_hub BINADD 路由（source=compiled_core，core=code/genome 拒绝，
exact/calc profile 放行），中枢调用带大整数验算门。
"""
import numpy as np

# 隐藏单元顺序: relu(4s-1.5), relu(4s-2.5), relu(4s-5.5), relu(4s-6.5),
#               relu(4s-9.5), relu(4s-10.5)   其中 s = a+b+carry
# f(s,0.5)=h0-h1, f(s,1.5)=h2-h3, f(s,2.5)=h4-h5
W1 = np.array([[4.0, 4.0, 4.0, 4.0, 4.0, 4.0]] * 3)          # 输入[a,b,carry] x 隐藏6
B1 = np.array([-1.5, -2.5, -5.5, -6.5, -9.5, -10.5])
W2 = np.array([[1.0, 0.0],    # h0 -> sum
               [-1.0, 0.0],   # h1
               [-1.0, 1.0],   # h2 -> -sum + carry'
               [1.0, -1.0],   # h3
               [1.0, 0.0],    # h4 -> sum
               [-1.0, 0.0]])  # h5
B2 = np.array([0.0, 0.0])

PROVENANCE = "compiled"
DOMAIN = "二进制比特串LSB在前,元素0/1,长度>=1任意长,不等长补0;输出同长和比特+末进位"


def step(a, b, carry):
    """一步转移：纯矩阵前向。输入可为连续值（测裕量用），返回 (sum, carry') 连续输出。"""
    x = np.array([float(a), float(b), float(carry)])
    h = np.maximum(x @ W1 + B1, 0.0)
    y = h @ W2 + B2
    return float(y[0]), float(y[1])


def _check_bits(bits, name):
    if not isinstance(bits, (list, tuple)) or len(bits) == 0:
        raise ValueError(f"{name} 须为非空比特列表(LSB在前)")
    for v in bits:
        if v not in (0, 1) or isinstance(v, bool):
            raise ValueError(f"{name} 元素只接受 0/1,收到 {v!r}")


def add_bits(a_bits, b_bits):
    """两串逐位相加。返回 (sum_bits 同长 LSB在前, carry_out)。"""
    _check_bits(a_bits, "a_bits")
    _check_bits(b_bits, "b_bits")
    n = max(len(a_bits), len(b_bits))
    out, carry = [], 0
    for i in range(n):
        a = a_bits[i] if i < len(a_bits) else 0
        b = b_bits[i] if i < len(b_bits) else 0
        s, c = step(a, b, carry)
        out.append(int(round(s)))
        carry = int(round(c))  # 状态吸附回 {0,1}
    return out, carry
