"""编译核入库验证（PROTOCOL 第8节）：一步转移穷举 + 长程不漂移 + 裕量 + 域外拒绝。"""
import itertools
import random
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from compiled_cores import step, add_bits

fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

# 1. 一步转移穷举：8 种 (a,b,carry) 输出恰为真值表 0/1（容差 1e-12）
ok = True
for a, b, c in itertools.product((0, 1), repeat=3):
    s, c2 = step(a, b, c)
    if abs(s - ((a + b + c) % 2)) > 1e-12 or abs(c2 - (1 if a + b + c >= 2 else 0)) > 1e-12:
        ok = False
check("一步转移穷举 8/8 精确", ok)

# 2. 长程：随机长度 1..64 与 Python 大整数对账 2000 例
rng = random.Random(20261226)
ok = True
for _ in range(2000):
    na, nb = rng.randint(1, 64), rng.randint(1, 64)
    a = [rng.randint(0, 1) for _ in range(na)]
    b = [rng.randint(0, 1) for _ in range(nb)]
    out, carry = add_bits(a, b)
    va = sum(v << i for i, v in enumerate(a))
    vb = sum(v << i for i, v in enumerate(b))
    got = sum(v << i for i, v in enumerate(out)) + (carry << max(na, nb))
    if got != va + vb:
        ok = False
        break
check("随机 1..64 位 2000 例与大整数对账", ok)

# 3. 超长程不漂移：4096 位全 1 加 1（进位链最长），及随机 4096 位
out, carry = add_bits([1] * 4096, [1])
check("4096位进位链全程传播", out == [0] * 4096 and carry == 1)
a = [rng.randint(0, 1) for _ in range(4096)]
b = [rng.randint(0, 1) for _ in range(4096)]
out, carry = add_bits(a, b)
va = sum(v << i for i, v in enumerate(a)); vb = sum(v << i for i, v in enumerate(b))
got = sum(v << i for i, v in enumerate(out)) + (carry << 4096)
check("随机 4096 位精确", got == va + vb)

# 4. 不吸附连续状态长程：carry 不取整直接喂回，4096 步仍精确
carry_f, outs = 0.0, []
for i in range(4096):
    s, carry_f = step(1, 1 if i == 0 else 0, carry_f)
    outs.append(s)
check("连续状态不吸附 4096 步无漂移", outs == [0.0] * 4096 and carry_f == 1.0)

# 5. 噪声裕量：a/b/carry 各扰动 ±0.12（s 总扰动 <=0.36<0.375）一步输出不变；
#    扰动推过拐点则如实测到翻转（裕量边界真实存在，不是无限）
ok = True
for a, b, c in itertools.product((0, 1), repeat=3):
    for da, db, dc in itertools.product((-0.12, 0.12), repeat=3):
        s, c2 = step(a + da, b + db, c + dc)
        if abs(s - ((a + b + c) % 2)) > 1e-9 or abs(c2 - (1 if a + b + c >= 2 else 0)) > 1e-9:
            ok = False
check("单输入扰动±0.12 一步输出不变", ok)
s, _ = step(1 + 0.3, 0 + 0.3, 0)  # s=1.6 越过 1.5 拐点,sum 应离开 1
check("扰动越拐点输出确实变化(裕量有界)", abs(s - 1.0) > 0.1)

# 6. 域外拒绝：非比特/空串/布尔
for bad in ([], [0, 2], [0.5], [True], "101"):
    try:
        add_bits(bad, [1])
        check(f"域外拒绝 {bad!r}", False)
    except ValueError:
        check(f"域外拒绝 {bad!r}", True)

print(f"\n{12 - len(fails)}/12 过" if not fails else f"\n失败: {fails}")
sys.exit(1 if fails else 0)
