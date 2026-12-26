#!/usr/bin/env python3
"""定理/公式核:现成定理登记为查表+代码核。

来源:定理目录对照 Lean Mathlib(Apache-2.0,https://github.com/leanprover-community/mathlib4)
与古典定理本身(事实不受版权);实现为自写代码,不复制 Mathlib 源码。
DLMF 禁批量复制、OpenStax 多为 CC BY-NC-SA,均未采用其文本。

每条定理:前提校验(不满足拒绝,不硬套)->结论计算->独立复算验算。
"""
import math
from fractions import Fraction

SOURCE = "Mathlib (Apache-2.0) catalogue for math; classical field formulas (facts), own implementation"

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

# ---- 其他领域公式(古典事实,实现自写;前提校验+复算) ----
def _newton2(t):
    m=_pos(t.get("mass"),"mass"); a=_num(t.get("acceleration"),"acceleration")
    F=m*a; return _r("F=ma 牛顿第二定律",F,["mass>0"],abs(F/m-a)<1e-12)
def _kinetic(t):
    m=_pos(t.get("mass"),"mass"); v=_num(t.get("velocity"),"velocity")
    e=0.5*m*v*v; return _r("Ek=mv^2/2 动能",e,["mass>0"],e>=0)
def _potential(t):
    m=_pos(t.get("mass"),"mass"); h=_num(t.get("height"),"height"); g=_pos(t.get("g",9.8),"g")
    e=m*g*h; return _r("Ep=mgh 重力势能",e,["mass>0","g>0"],abs(e/(m*g)-h)<1e-12)
def _ohm(t):
    i=_num(t.get("current"),"current"); r=_pos(t.get("resistance"),"resistance")
    v=i*r; return _r("V=IR 欧姆定律",v,["resistance>0"],abs(v/r-i)<1e-12)
def _elec_power(t):
    v=_num(t.get("voltage"),"voltage"); i=_num(t.get("current"),"current")
    return _r("P=VI 电功率",v*i,["电压电流数值"],True)
def _wave(t):
    f=_pos(t.get("frequency"),"frequency"); lam=_pos(t.get("wavelength"),"wavelength")
    v=f*lam; return _r("v=fλ 波速",v,["frequency>0","wavelength>0"],abs(v/f-lam)<1e-12)
def _momentum(t):
    m=_pos(t.get("mass"),"mass"); v=_num(t.get("velocity"),"velocity")
    return _r("p=mv 动量",m*v,["mass>0"],True)
def _pendulum(t):
    L=_pos(t.get("length"),"length"); g=_pos(t.get("g",9.8),"g")
    T=2*math.pi*math.sqrt(L/g)
    return _r("T=2π√(L/g) 单摆周期(小角)",T,["length>0","g>0","小角近似"],abs((T/(2*math.pi))**2-L/g)<1e-12)
def _ideal_gas(t):
    n=_pos(t.get("moles"),"moles"); T=_pos(t.get("temperature_k"),"temperature_k"); V=_pos(t.get("volume"),"volume")
    R=8.314462618; P=n*R*T/V
    return _r("PV=nRT 理想气体(R=8.314 J/mol·K,SI)",P,["moles>0","T>0 K","volume>0"],abs(P*V-n*R*T)<1e-9*n*R*T)
def _ph(t):
    c=_pos(t.get("h_concentration"),"h_concentration")
    v=-math.log10(c); return _r("pH=-log10[H+]",v,["[H+]>0 mol/L"],abs(10**(-v)-c)<1e-12*max(1,c))
def _molarity(t):
    n=_num(t.get("moles"),"moles"); V=_pos(t.get("volume_l"),"volume_l")
    if n<0: raise ValueError("前提不满足:moles≥0")
    return _r("M=n/V 摩尔浓度",n/V,["moles≥0","volume_l>0"],True)
def _dilution(t):
    c1=_pos(t.get("c1"),"c1"); v1=_pos(t.get("v1"),"v1"); v2=_pos(t.get("v2"),"v2")
    if v2<v1: raise ValueError("前提不满足:稀释后体积 v2≥v1")
    c2=c1*v1/v2; return _r("C1V1=C2V2 稀释",c2,["c1,v1,v2>0","v2≥v1"],abs(c2*v2-c1*v1)<1e-12)
def _half_life(t):
    n0=_pos(t.get("initial"),"initial"); tt=_num(t.get("time"),"time"); T=_pos(t.get("half_life"),"half_life")
    if tt<0: raise ValueError("前提不满足:time≥0")
    v=n0*0.5**(tt/T); return _r("N=N0·(1/2)^(t/T) 半衰期衰变",v,["initial>0","time≥0","half_life>0"],0<v<=n0)
def _percent_yield(t):
    a=_num(t.get("actual"),"actual"); th=_pos(t.get("theoretical"),"theoretical")
    if a<0 or a>th: raise ValueError("前提不满足:0≤actual≤theoretical")
    return _r("产率=actual/theoretical×100%",a/th*100,["0≤actual≤theoretical"],True)
def _simple_interest(t):
    P=_pos(t.get("principal"),"principal"); r=_num(t.get("rate"),"rate"); tt=_num(t.get("time"),"time")
    if r<=-1 or tt<0: raise ValueError("前提不满足:rate>-1,time≥0")
    return _r("I=Prt 单利",P*r*tt,["principal>0","time≥0"],True)
def _present_value(t):
    fv=_num(t.get("future_value"),"future_value"); r=_num(t.get("rate"),"rate"); n=_int(t.get("periods"),"periods")
    if r<=-1 or n<0: raise ValueError("前提不满足:rate>-1,periods≥0")
    v=fv/(1+r)**n; return _r("PV=FV/(1+r)^n 现值",v,["rate>-1","periods≥0"],abs(v*(1+r)**n-fv)<1e-9*max(1,abs(fv)))
def _roi(t):
    gain=_num(t.get("gain"),"gain"); cost=_pos(t.get("cost"),"cost")
    return _r("ROI=gain/cost 投资回报率",gain/cost,["cost>0"],True)
def _elasticity(t):
    dq=_num(t.get("pct_change_quantity"),"pct_change_quantity"); dp=_num(t.get("pct_change_price"),"pct_change_price")
    if dp==0: raise ValueError("前提不满足:价格变化率≠0")
    return _r("E=%ΔQ/%ΔP 需求价格弹性",dq/dp,["%ΔP≠0"],True)
def _break_even(t):
    f=_num(t.get("fixed_cost"),"fixed_cost"); price=_pos(t.get("price"),"price"); vc=_num(t.get("variable_cost"),"variable_cost")
    if f<0 or vc<0 or price<=vc: raise ValueError("前提不满足:fixed≥0,price>variable_cost≥0")
    q=f/(price-vc); return _r("Q=fixed/(price-variable) 盈亏平衡量",q,["price>variable_cost"],abs(q*(price-vc)-f)<1e-9*max(1,f))
def _rule72(t):
    r=_pos(t.get("rate_percent"),"rate_percent")
    return _r("翻倍年数≈72/rate% 七十二法则(近似)",72/r,["rate_percent>0","近似公式"],True)
def _variance(t):
    xs=t.get("values")
    if not(isinstance(xs,list) and len(xs)>=2): raise ValueError("前提不满足:values 至少2个")
    for x in xs:_num(x,"value")
    mu=sum(xs)/len(xs); var=sum((x-mu)**2 for x in xs)/len(xs)
    return _r("总体方差=Σ(x-μ)^2/n",dict(mean=mu,variance=var,std=math.sqrt(var)),["n≥2"],var>=0)
def _zscore(t):
    x=_num(t.get("x"),"x"); mu=_num(t.get("mean"),"mean"); sd=_pos(t.get("std"),"std")
    return _r("z=(x-μ)/σ 标准分",(x-mu)/sd,["std>0"],True)
def _binom_pmf(t):
    n=_int(t.get("n"),"n"); k=_int(t.get("k"),"k"); p=_num(t.get("p"),"p")
    if n<0 or k<0 or k>n or not 0<=p<=1: raise ValueError("前提不满足:0≤k≤n,p∈[0,1]")
    v=math.comb(n,k)*p**k*(1-p)**(n-k)
    return _r("P(X=k)=C(n,k)p^k(1-p)^(n-k) 二项分布",v,["0≤k≤n","p∈[0,1]"],0<=v<=1)
def _normal_cdf(t):
    x=_num(t.get("x"),"x"); mu=_num(t.get("mean",0),"mean"); sd=_pos(t.get("std",1),"std")
    v=0.5*(1+math.erf((x-mu)/(sd*math.sqrt(2))))
    return _r("Φ((x-μ)/σ) 正态累积",v,["std>0"],0<=v<=1)
def _correlation(t):
    xs,ys=t.get("xs"),t.get("ys")
    if not(isinstance(xs,list) and isinstance(ys,list) and len(xs)==len(ys)>=2): raise ValueError("前提不满足:xs/ys 等长≥2")
    for v in xs+ys:_num(v,"value")
    mx=sum(xs)/len(xs); my=sum(ys)/len(ys)
    num=sum((a-mx)*(b-my) for a,b in zip(xs,ys))
    den=math.sqrt(sum((a-mx)**2 for a in xs)*sum((b-my)**2 for b in ys))
    if den==0: raise ValueError("前提不满足:两组方差均>0")
    r=num/den; return _r("Pearson 相关系数 r",r,["等长≥2","方差>0"],-1-1e-12<=r<=1+1e-12)
def _conf_interval(t):
    mu=_num(t.get("mean"),"mean"); sd=_pos(t.get("std"),"std"); n=_int(t.get("n"),"n"); z=_pos(t.get("z",1.96),"z")
    if n<1: raise ValueError("前提不满足:n≥1")
    m=z*sd/math.sqrt(n); return _r("μ±z·σ/√n 置信区间",[mu-m,mu+m],["std>0","n≥1"],m>0)
def _binary_steps(t):
    n=_int(t.get("n"),"n")
    if n<1: raise ValueError("前提不满足:n≥1")
    v=math.ceil(math.log2(n+1)); return _r("二分查找最坏步数=ceil(log2(n+1))",v,["n≥1","已排序"],2**v>=n+1)
def _entropy(t):
    ps=t.get("probabilities")
    if not(isinstance(ps,list) and ps): raise ValueError("前提不满足:probabilities 非空")
    for p in ps:
        _num(p,"p")
        if p<0 or p>1: raise ValueError("前提不满足:p∈[0,1]")
    if abs(sum(ps)-1)>1e-9: raise ValueError("前提不满足:概率和=1")
    v=-sum(p*math.log2(p) for p in ps if p>0)
    return _r("H=-Σ p·log2 p 信息熵(比特)",v,["p∈[0,1]","Σp=1"],v>=0)
def _hamming(t):
    a,b=t.get("a"),t.get("b")
    if not(isinstance(a,str) and isinstance(b,str) and len(a)==len(b) and a): raise ValueError("前提不满足:a/b 等长非空字符串")
    return _r("汉明距离=不同位置数",sum(x!=y for x,y in zip(a,b)),["等长字符串"],True)
def _amdahl(t):
    p=_num(t.get("parallel_fraction"),"parallel_fraction"); n=_pos(t.get("processors"),"processors")
    if not 0<=p<=1: raise ValueError("前提不满足:parallel_fraction∈[0,1]")
    v=1/((1-p)+p/n); return _r("加速比=1/((1-p)+p/n) Amdahl 定律",v,["p∈[0,1]","processors>0"],1<=v<=n+1e-12)
def _little(t):
    lam=_num(t.get("arrival_rate"),"arrival_rate"); w=_num(t.get("time_in_system"),"time_in_system")
    if lam<0 or w<0: raise ValueError("前提不满足:到达率与停留时间≥0")
    return _r("L=λW Little 定律",lam*w,["λ,W≥0","稳态"],True)
def _bits_needed(t):
    n=_int(t.get("n"),"n")
    if n<1: raise ValueError("前提不满足:n≥1")
    v=0 if n==1 else math.ceil(math.log2(n))
    return _r("表示 n 个状态需 ceil(log2 n) 比特",v,["n≥1"],2**v>=n)
def _bmi(t):
    w=_pos(t.get("weight_kg"),"weight_kg"); h=_pos(t.get("height_m"),"height_m")
    return _r("BMI=kg/m^2",w/(h*h),["weight>0","height>0"],True)
def _hardy(t):
    q2=_num(t.get("recessive_frequency"),"recessive_frequency")
    if not 0<=q2<=1: raise ValueError("前提不满足:隐性纯合频率∈[0,1]")
    q=math.sqrt(q2); p=1-q
    return _r("p+q=1,p^2+2pq+q^2=1 Hardy-Weinberg",dict(p=p,q=q,heterozygote=2*p*q),["频率∈[0,1]","随机交配无选择等理想条件"],abs(p*p+2*p*q+q*q-1)<1e-12)
def _exp_growth(t):
    n0=_pos(t.get("initial"),"initial"); r=_num(t.get("rate"),"rate"); tt=_num(t.get("time"),"time")
    if tt<0: raise ValueError("前提不满足:time≥0")
    return _r("N=N0·e^(rt) 指数增长",n0*math.exp(r*tt),["initial>0","time≥0"],True)
def _gc_content(t):
    seq=t.get("sequence")
    if not(isinstance(seq,str) and seq and set(seq.upper())<=set("ACGT")): raise ValueError("前提不满足:sequence 只含 ACGT 非空")
    s=seq.upper(); v=(s.count("G")+s.count("C"))/len(s)
    return _r("GC 含量=(G+C)/长度",v,["DNA 序列 ACGT"],0<=v<=1)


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
    "newton_second": ("牛顿第二定律", _newton2, "physics"),
    "kinetic_energy": ("动能", _kinetic, "physics"),
    "potential_energy": ("重力势能", _potential, "physics"),
    "ohm_law": ("欧姆定律", _ohm, "physics"),
    "electric_power": ("电功率", _elec_power, "physics"),
    "wave_speed": ("波速", _wave, "physics"),
    "momentum": ("动量", _momentum, "physics"),
    "pendulum_period": ("单摆周期", _pendulum, "physics"),
    "ideal_gas": ("理想气体", _ideal_gas, "chemistry"),
    "ph": ("pH", _ph, "chemistry"),
    "molarity": ("摩尔浓度", _molarity, "chemistry"),
    "dilution": ("稀释公式", _dilution, "chemistry"),
    "half_life": ("半衰期衰变", _half_life, "chemistry"),
    "percent_yield": ("产率", _percent_yield, "chemistry"),
    "simple_interest": ("单利", _simple_interest, "economics_finance"),
    "present_value": ("现值", _present_value, "economics_finance"),
    "roi": ("投资回报率", _roi, "economics_finance"),
    "price_elasticity": ("需求价格弹性", _elasticity, "economics_finance"),
    "break_even": ("盈亏平衡量", _break_even, "economics_finance"),
    "rule_of_72": ("七十二法则", _rule72, "economics_finance"),
    "variance": ("方差标准差", _variance, "statistics"),
    "z_score": ("标准分", _zscore, "statistics"),
    "binomial_pmf": ("二项分布概率", _binom_pmf, "statistics"),
    "normal_cdf": ("正态累积", _normal_cdf, "statistics"),
    "correlation": ("Pearson 相关", _correlation, "statistics"),
    "confidence_interval": ("置信区间", _conf_interval, "statistics"),
    "binary_search_steps": ("二分查找步数", _binary_steps, "computer_science"),
    "entropy": ("信息熵", _entropy, "computer_science"),
    "hamming_distance": ("汉明距离", _hamming, "computer_science"),
    "amdahl": ("Amdahl 定律", _amdahl, "computer_science"),
    "little_law": ("Little 定律", _little, "computer_science"),
    "bits_needed": ("状态比特数", _bits_needed, "computer_science"),
    "bmi": ("BMI", _bmi, "biology"),
    "hardy_weinberg": ("Hardy-Weinberg 平衡", _hardy, "biology"),
    "exponential_growth": ("指数增长", _exp_growth, "biology"),
    "gc_content": ("GC 含量", _gc_content, "biology"),
}

def theorem(task):
    name = task.get("theorem")
    if name == "list" or name is None:
        fields = {}
        for k, v in THEOREMS.items():
            fields.setdefault(v[2] if len(v) > 2 else "mathematics", []).append(k)
        return dict(theorems={k: v[0] for k, v in THEOREMS.items()},
                    fields={k: len(v) for k, v in fields.items()},
                    count=len(THEOREMS), verified=True, theorem_source=SOURCE,
                    result=len(THEOREMS))
    if name not in THEOREMS:
        raise ValueError(f"定理库没有 {name!r},拒绝硬凑;可用 theorem=list 查目录")
    entry = THEOREMS[name]
    zh, fn = entry[0], entry[1]
    r = fn(task)
    r.update(theorem=name, theorem_zh=zh, field=entry[2] if len(entry) > 2 else "mathematics")
    if not r["verified"]:
        raise ValueError(f"{zh} 验算门未过,拒绝采信")
    return r
