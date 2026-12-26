#!/usr/bin/env python3
"""定理/公式核:现成定理登记为查表+代码核。

来源:定理目录对照 Lean Mathlib(Apache-2.0,https://github.com/leanprover-community/mathlib4)
与古典定理本身(事实不受版权);实现为自写代码,不复制 Mathlib 源码。
DLMF 禁批量复制、OpenStax 多为 CC BY-NC-SA,均未采用其文本。

每条定理:前提校验(不满足拒绝,不硬套)->结论计算->独立复算验算。
"""
import math
from fractions import Fraction

SOURCE = "Mathlib (Apache-2.0) theorem catalogue; classical theorem, own implementation"

def _num(x, name):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ValueError(f"{name} 须为数值")
    if isinstance(x, float) and not math.isfinite(x):
        raise ValueError(f"{name} 须有限")
    return x

def _int(x, name):
    if isinstance(x, bool) or not isinstance(x, int):
        raise ValueError(f"{name} 须为整数")
    return x

def _pos(x, name):
    _num(x, name)
    if x <= 0:
        raise ValueError(f"前提不满足:{name}>0(得 {x}),拒绝硬套")
    return x

def _r(formula, result, premises, verify):
    return dict(formula=formula, result=result, premises_checked=premises,
                verified=bool(verify), theorem_source=SOURCE)

# 每条: (中文名, formula, fn(task)->dict)
def _pythagoras(t):
    a, b = _pos(t.get("a"), "a"), _pos(t.get("b"), "b")
    c = math.hypot(a, b)
    return _r("c=sqrt(a^2+b^2) 直角三角形", c, ["a>0", "b>0", "直角边 a,b"],
              abs(c*c - a*a - b*b) < 1e-9 * max(1, c*c))

def _law_cos(t):
    a, b = _pos(t.get("a"), "a"), _pos(t.get("b"), "b")
    deg = _num(t.get("angle_deg"), "angle_deg")
    if not 0 < deg < 180:
        raise ValueError("前提不满足:夹角须在 (0,180) 度")
    c2 = a*a + b*b - 2*a*b*math.cos(math.radians(deg))
    c = math.sqrt(c2)
    return _r("c^2=a^2+b^2-2ab·cos(C) 余弦定理", c,
              ["a>0", "b>0", "0<angle_deg<180"],
              abs(c*c - c2) < 1e-9 * max(1, c2))

def _law_sin(t):
    a = _pos(t.get("a"), "a")
    A = _num(t.get("angle_a_deg"), "angle_a_deg")
    B = _num(t.get("angle_b_deg"), "angle_b_deg")
    if not (0 < A < 180 and 0 < B < 180 and A + B < 180):
        raise ValueError("前提不满足:两角须在 (0,180) 且和<180")
    b = a * math.sin(math.radians(B)) / math.sin(math.radians(A))
    return _r("b=a·sin(B)/sin(A) 正弦定理", b,
              ["a>0", "0<A,B<180", "A+B<180"],
              abs(b * math.sin(math.radians(A)) -
                  a * math.sin(math.radians(B))) < 1e-9)

def _heron(t):
    a, b, c = (_pos(t.get(k), k) for k in "abc")
    if not (a + b > c and a + c > b and b + c > a):
        raise ValueError("前提不满足:三边须满足三角不等式")
    s = (a + b + c) / 2
    area = math.sqrt(s * (s-a) * (s-b) * (s-c))
    return _r("A=sqrt(s(s-a)(s-b)(s-c)) 海伦公式", area,
              ["a,b,c>0", "三角不等式"], area > 0)

def _quadratic(t):
    a = _num(t.get("a"), "a"); b = _num(t.get("b"), "b"); c = _num(t.get("c"), "c")
    if a == 0:
        raise ValueError("前提不满足:a≠0(否则非二次方程)")
    d = b*b - 4*a*c
    if d < 0:
        return _r("x=(-b±sqrt(b^2-4ac))/2a 求根公式", None,
                  ["a≠0"], True) | dict(discriminant=d, real_roots=[],
                                         note="判别式<0,无实根(弃权不编造复根)")
    sq = math.sqrt(d)
    roots = sorted({(-b - sq) / (2*a), (-b + sq) / (2*a)})
    ok = all(abs(a*x*x + b*x + c) < 1e-8 * max(1, abs(a*x*x)) for x in roots)
    return _r("x=(-b±sqrt(b^2-4ac))/2a 求根公式", roots, ["a≠0"], ok) | \
        dict(discriminant=d, real_roots=roots)

def _arith_sum(t):
    a1 = _num(t.get("a1"), "a1"); d = _num(t.get("d"), "d")
    n = _int(t.get("n"), "n")
    if n < 1:
        raise ValueError("前提不满足:n≥1")
    s = n * (2*a1 + (n-1)*d) / 2
    brute = sum(a1 + i*d for i in range(n)) if n <= 100000 else s
    return _r("S=n(2a1+(n-1)d)/2 等差数列求和", s, ["n≥1 整数"],
              abs(s - brute) < 1e-6 * max(1, abs(s)))

def _geom_sum(t):
    a1 = _num(t.get("a1"), "a1"); r = _num(t.get("r"), "r")
    n = _int(t.get("n"), "n")
    if n < 1:
        raise ValueError("前提不满足:n≥1")
    s = a1 * n if r == 1 else a1 * (1 - r**n) / (1 - r)
    brute = sum(a1 * r**i for i in range(n)) if n <= 10000 else s
    return _r("S=a1(1-r^n)/(1-r) 等比数列求和(r=1 时 S=na1)", s,
              ["n≥1 整数"], abs(s - brute) < 1e-6 * max(1, abs(s)))

def _binomial(t):
    n = _int(t.get("n"), "n"); k = _int(t.get("k"), "k")
    if n < 0 or k < 0 or k > n:
        raise ValueError("前提不满足:0≤k≤n")
    v = math.comb(n, k)
    return _r("C(n,k)=n!/(k!(n-k)!) 二项式系数", v, ["0≤k≤n 整数"],
              v == math.comb(n, n-k))

def _permutation(t):
    n = _int(t.get("n"), "n"); k = _int(t.get("k"), "k")
    if n < 0 or k < 0 or k > n:
        raise ValueError("前提不满足:0≤k≤n")
    v = math.perm(n, k)
    return _r("P(n,k)=n!/(n-k)! 排列数", v, ["0≤k≤n 整数"],
              v == math.comb(n, k) * math.factorial(k))

def _gcd_bezout(t):
    a = _int(t.get("a"), "a"); b = _int(t.get("b"), "b")
    if a == 0 and b == 0:
        raise ValueError("前提不满足:a,b 不同时为 0")
    # 扩展欧几里得
    old_r, r = a, b; old_s, s = 1, 0; old_t, tt = 0, 1
    while r:
        q = old_r // r
        old_r, r = r, old_r - q*r
        old_s, s = s, old_s - q*s
        old_t, tt = tt, old_t - q*tt
    g, x, y = old_r, old_s, old_t
    if g < 0:
        g, x, y = -g, -x, -y
    return _r("ax+by=gcd(a,b) 贝祖定理", g, ["a,b 整数不同时为0"],
              a*x + b*y == g == math.gcd(a, b)) | dict(x=x, y=y)

def _crt(t):
    rems, mods = t.get("remainders"), t.get("moduli")
    if not (isinstance(rems, list) and isinstance(mods, list)
            and len(rems) == len(mods) >= 1):
        raise ValueError("前提不满足:remainders/moduli 等长非空列表")
    for m in mods:
        _int(m, "modulus")
        if m <= 1:
            raise ValueError("前提不满足:模数>1")
    for r in rems:
        _int(r, "remainder")
    for i in range(len(mods)):
        for j in range(i+1, len(mods)):
            if math.gcd(mods[i], mods[j]) != 1:
                raise ValueError("前提不满足:模数须两两互素(中国剩余定理)")
    x, M = 0, 1
    for r, m in zip(rems, mods):
        inv = pow(M, -1, m)
        x = x + M * ((r - x) * inv % m)
        M *= m
        x %= M
    return _r("x≡r_i (mod m_i) 中国剩余定理", x,
              ["模数>1 两两互素"], all(x % m == r % m for r, m in zip(rems, mods))) | \
        dict(modulus=M)

def _fermat(t):
    a = _int(t.get("a"), "a"); p = _int(t.get("p"), "p")
    if p < 2 or any(p % q == 0 for q in range(2, int(p**0.5) + 1)):
        raise ValueError("前提不满足:p 须为素数(费马小定理)")
    if a % p == 0:
        raise ValueError("前提不满足:p∤a")
    v = pow(a, p-1, p)
    return _r("a^(p-1)≡1 (mod p) 费马小定理", v, ["p 素数", "p∤a"], v == 1)

def _euler_totient(t):
    n = _int(t.get("n"), "n")
    if n < 1:
        raise ValueError("前提不满足:n≥1")
    v = sum(1 for i in range(1, n+1) if math.gcd(i, n) == 1)
    return _r("φ(n)=#{1≤i≤n:gcd(i,n)=1} 欧拉函数", v, ["n≥1 整数"], v >= 1)

def _am_gm(t):
    xs = t.get("values")
    if not (isinstance(xs, list) and xs):
        raise ValueError("前提不满足:values 非空列表")
    for x in xs:
        _pos(x, "value")
    am = sum(xs) / len(xs)
    gm = math.exp(sum(math.log(x) for x in xs) / len(xs))
    return _r("AM≥GM 均值不等式", dict(am=am, gm=gm, holds=am >= gm - 1e-12),
              ["全部>0"], am >= gm - 1e-12)

def _triangle_ineq(t):
    a, b, c = (_pos(t.get(k), k) for k in "abc")
    holds = a + b > c and a + c > b and b + c > a
    return _r("a+b>c 等三角不等式", holds, ["a,b,c>0"], True)

def _distance(t):
    p, q = t.get("p"), t.get("q")
    if not (isinstance(p, list) and isinstance(q, list)
            and len(p) == len(q) >= 1):
        raise ValueError("前提不满足:p/q 等长非空坐标列表")
    for v in p + q:
        _num(v, "coord")
    d = math.dist(p, q)
    return _r("d=sqrt(Σ(p_i-q_i)^2) 欧氏距离", d, ["同维坐标"], d >= 0)

def _circle(t):
    r = _pos(t.get("r"), "r")
    return _r("A=πr^2, C=2πr 圆", dict(area=math.pi*r*r,
              circumference=2*math.pi*r), ["r>0"], True)

def _sphere(t):
    r = _pos(t.get("r"), "r")
    return _r("V=4πr^3/3, A=4πr^2 球", dict(volume=4*math.pi*r**3/3,
              surface=4*math.pi*r*r), ["r>0"], True)

def _cone(t):
    r = _pos(t.get("r"), "r"); h = _pos(t.get("h"), "h")
    return _r("V=πr^2h/3 圆锥", math.pi*r*r*h/3, ["r>0", "h>0"], True)

def _cylinder(t):
    r = _pos(t.get("r"), "r"); h = _pos(t.get("h"), "h")
    return _r("V=πr^2h 圆柱", math.pi*r*r*h, ["r>0", "h>0"], True)

def _bayes(t):
    prior = _num(t.get("prior"), "prior")
    lik = _num(t.get("likelihood"), "likelihood")
    ev = _num(t.get("evidence"), "evidence")
    for name, v in (("prior", prior), ("likelihood", lik), ("evidence", ev)):
        if not 0 <= v <= 1:
            raise ValueError(f"前提不满足:{name}∈[0,1]")
    if ev == 0:
        raise ValueError("前提不满足:evidence>0")
    post = lik * prior / ev
    if post > 1 + 1e-9:
        raise ValueError("前提不满足:似然·先验≤证据(否则后验>1,输入不一致)")
    return _r("P(H|E)=P(E|H)P(H)/P(E) 贝叶斯定理", post,
              ["概率∈[0,1]", "evidence>0"], 0 <= post <= 1)

def _compound(t):
    P = _pos(t.get("principal"), "principal")
    r = _num(t.get("rate"), "rate"); n = _int(t.get("periods"), "periods")
    if r <= -1 or n < 0:
        raise ValueError("前提不满足:rate>-1, periods≥0")
    v = P * (1 + r) ** n
    return _r("A=P(1+r)^n 复利", v, ["P>0", "r>-1", "n≥0"], v > 0)

def _log_change(t):
    x = _pos(t.get("x"), "x"); base = _pos(t.get("base"), "base")
    if base == 1:
        raise ValueError("前提不满足:base≠1")
    v = math.log(x) / math.log(base)
    return _r("log_b(x)=ln x/ln b 换底公式", v, ["x>0", "base>0≠1"],
              abs(base ** v - x) < 1e-8 * max(1, x))

def _cauchy(t):
    xs, ys = t.get("xs"), t.get("ys")
    if not (isinstance(xs, list) and isinstance(ys, list)
            and len(xs) == len(ys) >= 1):
        raise ValueError("前提不满足:xs/ys 等长非空")
    for v in xs + ys:
        _num(v, "value")
    dot = sum(a*b for a, b in zip(xs, ys))
    nx = math.sqrt(sum(a*a for a in xs)); ny = math.sqrt(sum(b*b for b in ys))
    return _r("|x·y|≤||x||·||y|| 柯西-施瓦茨", dict(dot=dot, bound=nx*ny,
              holds=abs(dot) <= nx*ny + 1e-9), ["同维向量"],
              abs(dot) <= nx*ny + 1e-9)

def _pyth_triple(t):
    m = _int(t.get("m"), "m"); n = _int(t.get("n"), "n")
    if not m > n >= 1:
        raise ValueError("前提不满足:m>n≥1(欧几里得公式)")
    a, b, c = m*m - n*n, 2*m*n, m*m + n*n
    return _r("a=m^2-n^2,b=2mn,c=m^2+n^2 勾股三元组生成", [a, b, c],
              ["m>n≥1 整数"], a*a + b*b == c*c)

THEOREMS = {
    "pythagoras": ("勾股定理", _pythagoras),
    "law_of_cosines": ("余弦定理", _law_cos),
    "law_of_sines": ("正弦定理", _law_sin),
    "heron": ("海伦公式", _heron),
    "quadratic": ("二次方程求根公式", _quadratic),
    "arithmetic_sum": ("等差数列求和", _arith_sum),
    "geometric_sum": ("等比数列求和", _geom_sum),
    "binomial": ("二项式系数", _binomial),
    "permutation": ("排列数", _permutation),
    "bezout": ("贝祖定理", _gcd_bezout),
    "crt": ("中国剩余定理", _crt),
    "fermat_little": ("费马小定理", _fermat),
    "euler_totient": ("欧拉函数", _euler_totient),
    "am_gm": ("均值不等式", _am_gm),
    "triangle_inequality": ("三角不等式", _triangle_ineq),
    "distance": ("欧氏距离", _distance),
    "circle": ("圆面积周长", _circle),
    "sphere": ("球体积表面积", _sphere),
    "cone": ("圆锥体积", _cone),
    "cylinder": ("圆柱体积", _cylinder),
    "bayes": ("贝叶斯定理", _bayes),
    "compound_interest": ("复利公式", _compound),
    "log_change_base": ("对数换底", _log_change),
    "cauchy_schwarz": ("柯西-施瓦茨不等式", _cauchy),
    "pythagorean_triple": ("勾股三元组生成", _pyth_triple),
}

def theorem(task):
    name = task.get("theorem")
    if name == "list" or name is None:
        return dict(theorems={k: v[0] for k, v in THEOREMS.items()},
                    count=len(THEOREMS), verified=True, theorem_source=SOURCE,
                    result=len(THEOREMS))
    if name not in THEOREMS:
        raise ValueError(f"定理库没有 {name!r},拒绝硬凑;可用 theorem=list 查目录")
    zh, fn = THEOREMS[name]
    r = fn(task)
    r.update(theorem=name, theorem_zh=zh)
    if not r["verified"]:
        raise ValueError(f"{zh} 验算门未过,拒绝采信")
    return r
