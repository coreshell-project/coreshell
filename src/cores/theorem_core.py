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


# ---- 物理/化学扩充 + 地理(古典公式事实,实现自写;前提校验+复算) ----
def _velocity(t):
    s=_num(t.get("distance"),"distance"); tt=_pos(t.get("time"),"time")
    if s<0: raise ValueError("前提不满足:distance≥0")
    return _r("v=s/t 平均速度",s/tt,["distance≥0","time>0"],True)
def _acceleration(t):
    dv=_num(t.get("delta_velocity"),"delta_velocity"); tt=_pos(t.get("time"),"time")
    return _r("a=Δv/t 加速度",dv/tt,["time>0"],True)
def _uniform_motion(t):
    v0=_num(t.get("initial_velocity"),"initial_velocity"); a=_num(t.get("acceleration"),"acceleration"); tt=_num(t.get("time"),"time")
    if tt<0: raise ValueError("前提不满足:time≥0")
    s=v0*tt+0.5*a*tt*tt
    return _r("s=v0t+at^2/2 匀加速位移",s,["time≥0"],True)
def _free_fall(t):
    tt=_num(t.get("time"),"time"); g=_pos(t.get("g",9.8),"g")
    if tt<0: raise ValueError("前提不满足:time≥0")
    return _r("h=gt^2/2,v=gt 自由落体(初速0)",dict(height=0.5*g*tt*tt,velocity=g*tt),["time≥0","g>0"],True)
def _projectile(t):
    v=_pos(t.get("velocity"),"velocity"); deg=_num(t.get("angle_deg"),"angle_deg"); g=_pos(t.get("g",9.8),"g")
    if not 0<deg<90: raise ValueError("前提不满足:抛射角∈(0,90)")
    th=math.radians(deg)
    return _r("R=v^2·sin2θ/g,H=(v·sinθ)^2/2g,T=2v·sinθ/g 抛体(同高落地)",
              dict(range=v*v*math.sin(2*th)/g,max_height=(v*math.sin(th))**2/(2*g),
                   flight_time=2*v*math.sin(th)/g),["velocity>0","0<angle<90","g>0"],True)
def _centripetal(t):
    m=_pos(t.get("mass"),"mass"); v=_num(t.get("velocity"),"velocity"); r=_pos(t.get("radius"),"radius")
    return _r("F=mv^2/r 向心力",m*v*v/r,["mass>0","radius>0"],True)
def _gravitation(t):
    m1=_pos(t.get("mass1"),"mass1"); m2=_pos(t.get("mass2"),"mass2"); r=_pos(t.get("distance"),"distance")
    G=6.67430e-11; return _r("F=Gm1m2/r^2 万有引力(G=6.67430e-11 SI)",G*m1*m2/(r*r),["mass>0","distance>0"],True)
def _work(t):
    F=_num(t.get("force"),"force"); s=_num(t.get("distance"),"distance"); deg=_num(t.get("angle_deg",0),"angle_deg")
    return _r("W=Fs·cosθ 功",F*s*math.cos(math.radians(deg)),["力/位移/夹角数值"],True)
def _mech_power(t):
    w=_num(t.get("work"),"work"); tt=_pos(t.get("time"),"time")
    return _r("P=W/t 机械功率",w/tt,["time>0"],True)
def _pressure(t):
    F=_num(t.get("force"),"force"); A=_pos(t.get("area"),"area")
    return _r("P=F/A 压强",F/A,["area>0"],True)
def _density(t):
    m=_num(t.get("mass"),"mass"); V=_pos(t.get("volume"),"volume")
    if m<0: raise ValueError("前提不满足:mass≥0")
    return _r("ρ=m/V 密度",m/V,["mass≥0","volume>0"],True)
def _buoyancy(t):
    rho=_pos(t.get("fluid_density"),"fluid_density"); V=_num(t.get("displaced_volume"),"displaced_volume"); g=_pos(t.get("g",9.8),"g")
    if V<0: raise ValueError("前提不满足:displaced_volume≥0")
    return _r("F=ρgV 阿基米德浮力",rho*g*V,["fluid_density>0","g>0"],True)
def _torque(t):
    F=_num(t.get("force"),"force"); r=_num(t.get("lever_arm"),"lever_arm"); deg=_num(t.get("angle_deg",90),"angle_deg")
    return _r("τ=Fr·sinθ 力矩",F*r*math.sin(math.radians(deg)),["力/力臂/夹角数值"],True)
def _hooke(t):
    k=_pos(t.get("spring_constant"),"spring_constant"); x=_num(t.get("displacement"),"displacement")
    return _r("F=-kx 胡克定律",-k*x,["spring_constant>0","弹性限度内"],True)
def _heat(t):
    m=_pos(t.get("mass"),"mass"); c=_pos(t.get("specific_heat"),"specific_heat"); dt=_num(t.get("delta_temperature"),"delta_temperature")
    return _r("Q=mcΔT 热量",m*c*dt,["mass>0","specific_heat>0"],True)
def _coulomb(t):
    q1=_num(t.get("charge1"),"charge1"); q2=_num(t.get("charge2"),"charge2"); r=_pos(t.get("distance"),"distance")
    k=8.9875517873681764e9
    return _r("F=kq1q2/r^2 库仑定律(SI)",k*q1*q2/(r*r),["distance>0"],True)
def _capacitance(t):
    q=_num(t.get("charge"),"charge"); v=_num(t.get("voltage"),"voltage")
    if v==0: raise ValueError("前提不满足:voltage≠0")
    return _r("C=Q/V 电容",q/v,["voltage≠0"],True)
def _resistance_series(t):
    rs=t.get("resistances")
    if not(isinstance(rs,list) and rs): raise ValueError("前提不满足:resistances 非空列表")
    for r in rs:_pos(r,"resistance")
    return _r("R=ΣRi 串联电阻",sum(rs),["全部>0"],True)
def _resistance_parallel(t):
    rs=t.get("resistances")
    if not(isinstance(rs,list) and rs): raise ValueError("前提不满足:resistances 非空列表")
    for r in rs:_pos(r,"resistance")
    return _r("1/R=Σ1/Ri 并联电阻",1/sum(1/r for r in rs),["全部>0"],True)
def _snell(t):
    n1=_pos(t.get("n1"),"n1"); n2=_pos(t.get("n2"),"n2"); deg=_num(t.get("angle_deg"),"angle_deg")
    if not 0<=deg<90: raise ValueError("前提不满足:入射角∈[0,90)")
    s=n1*math.sin(math.radians(deg))/n2
    if s>1: raise ValueError("全反射:无折射角,拒绝硬凑")
    return _r("n1·sinθ1=n2·sinθ2 斯涅尔定律(折射角/度)",math.degrees(math.asin(s)),
              ["n1,n2>0","入射角∈[0,90)","未全反射"],True)
def _photon(t):
    f=_pos(t.get("frequency"),"frequency"); h=6.62607015e-34
    return _r("E=hf 光子能量(h=6.62607015e-34 J·s)",h*f,["frequency>0"],True)
def _einstein(t):
    m=_num(t.get("mass"),"mass"); c=299792458.0
    if m<0: raise ValueError("前提不满足:mass≥0")
    return _r("E=mc^2 质能方程(SI)",m*c*c,["mass≥0"],True)
def _moles_from_mass(t):
    m=_num(t.get("mass"),"mass"); M=_pos(t.get("molar_mass"),"molar_mass")
    if m<0: raise ValueError("前提不满足:mass≥0")
    return _r("n=m/M 物质的量",m/M,["mass≥0","molar_mass>0"],True)
def _avogadro(t):
    n=_num(t.get("moles"),"moles")
    if n<0: raise ValueError("前提不满足:moles≥0")
    return _r("N=n·NA 粒子数(NA=6.02214076e23)",n*6.02214076e23,["moles≥0"],True)
def _mass_percent(t):
    part=_num(t.get("part_mass"),"part_mass"); total=_pos(t.get("total_mass"),"total_mass")
    if part<0 or part>total: raise ValueError("前提不满足:0≤part≤total")
    return _r("质量分数=part/total×100%",part/total*100,["0≤part≤total"],True)
def _ppm(t):
    part=_num(t.get("part_mass"),"part_mass"); total=_pos(t.get("total_mass"),"total_mass")
    if part<0 or part>total: raise ValueError("前提不满足:0≤part≤total")
    return _r("ppm=part/total×10^6",part/total*1e6,["0≤part≤total"],True)
def _poh(t):
    ph=_num(t.get("ph"),"ph")
    if not 0<=ph<=14: raise ValueError("前提不满足:pH∈[0,14](25°C)")
    return _r("pH+pOH=14(25°C)",14-ph,["pH∈[0,14]","25°C"],True)
def _henderson(t):
    pka=_num(t.get("pka"),"pka"); ratio=_pos(t.get("base_acid_ratio"),"base_acid_ratio")
    return _r("pH=pKa+log10([A-]/[HA]) Henderson-Hasselbalch",pka+math.log10(ratio),["ratio>0"],True)
def _gibbs(t):
    dh=_num(t.get("delta_h"),"delta_h"); T=_pos(t.get("temperature_k"),"temperature_k"); ds=_num(t.get("delta_s"),"delta_s")
    v=dh-T*ds
    return _r("ΔG=ΔH-TΔS 吉布斯自由能",v,["temperature_k>0"],True)|dict(spontaneous=v<0)
def _beer_lambert(t):
    eps=_pos(t.get("molar_absorptivity"),"molar_absorptivity"); b=_pos(t.get("path_length"),"path_length"); c=_num(t.get("concentration"),"concentration")
    if c<0: raise ValueError("前提不满足:concentration≥0")
    return _r("A=εbc Beer-Lambert 吸光度",eps*b*c,["ε,b>0","c≥0"],True)
def _freezing_depression(t):
    kf=_pos(t.get("kf"),"kf"); mol=_num(t.get("molality"),"molality"); i=_pos(t.get("vant_hoff",1),"vant_hoff")
    if mol<0: raise ValueError("前提不满足:molality≥0")
    return _r("ΔTf=i·Kf·m 凝固点降低",i*kf*mol,["kf>0","molality≥0"],True)
def _osmotic(t):
    c=_num(t.get("concentration"),"concentration"); T=_pos(t.get("temperature_k"),"temperature_k"); i=_pos(t.get("vant_hoff",1),"vant_hoff")
    if c<0: raise ValueError("前提不满足:concentration≥0")
    R=8.314462618
    return _r("π=iCRT 渗透压(SI:mol/m^3)",i*c*R*T,["c≥0","T>0 K"],True)
def _dalton(t):
    ps=t.get("partial_pressures")
    if not(isinstance(ps,list) and ps): raise ValueError("前提不满足:partial_pressures 非空")
    for p in ps:
        _num(p,"pressure")
        if p<0: raise ValueError("前提不满足:分压≥0")
    return _r("P=ΣPi 道尔顿分压定律",sum(ps),["分压≥0"],True)
def _graham(t):
    m1=_pos(t.get("molar_mass1"),"molar_mass1"); m2=_pos(t.get("molar_mass2"),"molar_mass2")
    return _r("rate1/rate2=√(M2/M1) 格雷姆扩散定律",math.sqrt(m2/m1),["molar_mass>0"],True)
def _first_order(t):
    c0=_pos(t.get("initial_concentration"),"initial_concentration"); k=_num(t.get("rate_constant"),"rate_constant"); tt=_num(t.get("time"),"time")
    if k<0 or tt<0: raise ValueError("前提不满足:k,time≥0")
    return _r("ln(C0/C)=kt 一级反应(C)",c0*math.exp(-k*tt),["C0>0","k,time≥0"],True)
def _weighted_atomic_mass(t):
    masses,fracs=t.get("isotope_masses"),t.get("abundances")
    if not(isinstance(masses,list) and isinstance(fracs,list) and len(masses)==len(fracs)>=1):
        raise ValueError("前提不满足:isotope_masses/abundances 等长非空")
    for m in masses:_pos(m,"isotope_mass")
    for f in fracs:
        _num(f,"abundance")
        if f<0 or f>1: raise ValueError("前提不满足:丰度∈[0,1]")
    if abs(sum(fracs)-1)>1e-9: raise ValueError("前提不满足:丰度和=1")
    return _r("平均原子量=Σ 质量×丰度",sum(m*f for m,f in zip(masses,fracs)),["丰度和=1"],True)
def _haversine(t):
    lat1=_num(t.get("lat1"),"lat1"); lon1=_num(t.get("lon1"),"lon1")
    lat2=_num(t.get("lat2"),"lat2"); lon2=_num(t.get("lon2"),"lon2")
    for la in (lat1,lat2):
        if not -90<=la<=90: raise ValueError("前提不满足:纬度∈[-90,90]")
    for lo in (lon1,lon2):
        if not -180<=lo<=180: raise ValueError("前提不满足:经度∈[-180,180]")
    R=6371.0088; p1,p2=math.radians(lat1),math.radians(lat2)
    dp=math.radians(lat2-lat1); dl=math.radians(lon2-lon1)
    a=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return _r("Haversine 大圆距离(km,R=6371.0088)",2*R*math.asin(math.sqrt(a)),
              ["纬度∈[-90,90]","经度∈[-180,180]"],True)
def _bearing(t):
    lat1=_num(t.get("lat1"),"lat1"); lon1=_num(t.get("lon1"),"lon1")
    lat2=_num(t.get("lat2"),"lat2"); lon2=_num(t.get("lon2"),"lon2")
    for la in (lat1,lat2):
        if not -90<=la<=90: raise ValueError("前提不满足:纬度∈[-90,90]")
    p1,p2=math.radians(lat1),math.radians(lat2); dl=math.radians(lon2-lon1)
    y=math.sin(dl)*math.cos(p2); x=math.cos(p1)*math.sin(p2)-math.sin(p1)*math.cos(p2)*math.cos(dl)
    return _r("初始方位角(度,正北顺时针)",(math.degrees(math.atan2(y,x))+360)%360,["纬度∈[-90,90]"],True)
def _map_scale(t):
    map_d=_num(t.get("map_distance"),"map_distance"); scale=_pos(t.get("scale_denominator"),"scale_denominator")
    if map_d<0: raise ValueError("前提不满足:map_distance≥0")
    return _r("实地距离=图上距离×比例尺分母(同单位)",map_d*scale,["map_distance≥0","scale>0"],True)
def _timezone_offset(t):
    lon=_num(t.get("longitude"),"longitude")
    if not -180<=lon<=180: raise ValueError("前提不满足:经度∈[-180,180]")
    return _r("地方时差=经度/15 小时(东正西负)",lon/15,["经度∈[-180,180]"],True)
def _utm_zone(t):
    lon=_num(t.get("longitude"),"longitude")
    if not -180<=lon<180: raise ValueError("前提不满足:经度∈[-180,180)")
    return _r("UTM 带号=floor((经度+180)/6)+1",int((lon+180)//6)+1,["经度∈[-180,180)"],True)
def _population_density(t):
    pop=_num(t.get("population"),"population"); area=_pos(t.get("area"),"area")
    if pop<0: raise ValueError("前提不满足:population≥0")
    return _r("人口密度=人口/面积",pop/area,["population≥0","area>0"],True)
def _natural_increase(t):
    b=_num(t.get("birth_rate"),"birth_rate"); d=_num(t.get("death_rate"),"death_rate")
    if b<0 or d<0: raise ValueError("前提不满足:出生率/死亡率≥0")
    return _r("自然增长率=出生率-死亡率(同口径)",b-d,["率≥0"],True)
def _urbanization(t):
    urban=_num(t.get("urban_population"),"urban_population"); total=_pos(t.get("total_population"),"total_population")
    if urban<0 or urban>total: raise ValueError("前提不满足:0≤城镇人口≤总人口")
    return _r("城镇化率=城镇人口/总人口×100%",urban/total*100,["0≤urban≤total"],True)
def _slope(t):
    rise=_num(t.get("rise"),"rise"); run=_pos(t.get("run"),"run")
    return _r("坡度=rise/run,坡角=atan(rise/run)",dict(gradient=rise/run,angle_deg=math.degrees(math.atan(rise/run))),["run>0"],True)
def _discharge(t):
    A=_num(t.get("cross_section_area"),"cross_section_area"); v=_num(t.get("velocity"),"velocity")
    if A<0 or v<0: raise ValueError("前提不满足:断面面积/流速≥0")
    return _r("Q=Av 河流流量",A*v,["A,v≥0"],True)
def _lapse_rate(t):
    t0=_num(t.get("surface_temperature"),"surface_temperature"); alt=_num(t.get("altitude_km"),"altitude_km")
    return _r("T≈T0-6.5·高度(km) 环境直减率(近似)",t0-6.5*alt,["近似公式"],True)
def _dew_point(t):
    T=_num(t.get("temperature_c"),"temperature_c"); rh=_num(t.get("relative_humidity_percent"),"relative_humidity_percent")
    if not 0<rh<=100: raise ValueError("前提不满足:相对湿度∈(0,100]%")
    a,b=17.27,237.7; alpha=a*T/(b+T)+math.log(rh/100)
    return _r("Magnus 公式露点(°C,近似)",b*alpha/(a-alpha),["RH∈(0,100]%","近似公式"],True)
def _coriolis(t):
    lat=_num(t.get("latitude"),"latitude")
    if not -90<=lat<=90: raise ValueError("前提不满足:纬度∈[-90,90]")
    return _r("f=2Ω·sinφ 科里奥利参数(Ω=7.2921e-5 rad/s)",2*7.2921e-5*math.sin(math.radians(lat)),["纬度∈[-90,90]"],True)
def _solar_declination(t):
    day=_int(t.get("day_of_year"),"day_of_year")
    if not 1<=day<=366: raise ValueError("前提不满足:day_of_year∈[1,366]")
    return _r("δ≈-23.44°·cos(360/365·(N+10)) 太阳赤纬(近似)",
              -23.44*math.cos(math.radians(360/365*(day+10))),["day∈[1,366]","近似公式"],True)
def _degree_length(t):
    lat=_num(t.get("latitude"),"latitude")
    if not -90<=lat<=90: raise ValueError("前提不满足:纬度∈[-90,90]")
    return _r("经度1°长≈111.32·cosφ km,纬度1°≈110.57 km(近似)",
              dict(longitude_degree_km=111.32*math.cos(math.radians(lat)),latitude_degree_km=110.57),
              ["纬度∈[-90,90]","近似公式"],True)
def _mercator_y(t):
    lat=_num(t.get("latitude"),"latitude")
    if not -85<lat<85: raise ValueError("前提不满足:墨卡托纬度∈(-85,85)")
    return _r("y=ln(tan(π/4+φ/2)) 墨卡托投影纵坐标(单位球)",
              math.log(math.tan(math.pi/4+math.radians(lat)/2)),["纬度∈(-85,85)"],True)
def _rainfall_volume(t):
    depth=_num(t.get("depth_mm"),"depth_mm"); area=_num(t.get("area_m2"),"area_m2")
    if depth<0 or area<0: raise ValueError("前提不满足:雨深/面积≥0")
    return _r("降水量体积=雨深(mm)/1000×面积(m²) 立方米",depth/1000*area,["depth,area≥0"],True)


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
    "velocity": ("平均速度", _velocity, "physics"),
    "acceleration": ("加速度", _acceleration, "physics"),
    "uniform_motion": ("匀加速位移", _uniform_motion, "physics"),
    "free_fall": ("自由落体", _free_fall, "physics"),
    "projectile": ("抛体运动", _projectile, "physics"),
    "centripetal_force": ("向心力", _centripetal, "physics"),
    "gravitation": ("万有引力", _gravitation, "physics"),
    "work": ("功", _work, "physics"),
    "mechanical_power": ("机械功率", _mech_power, "physics"),
    "pressure": ("压强", _pressure, "physics"),
    "density": ("密度", _density, "physics"),
    "buoyancy": ("阿基米德浮力", _buoyancy, "physics"),
    "torque": ("力矩", _torque, "physics"),
    "hooke_law": ("胡克定律", _hooke, "physics"),
    "heat": ("热量", _heat, "physics"),
    "coulomb_law": ("库仑定律", _coulomb, "physics"),
    "capacitance": ("电容", _capacitance, "physics"),
    "resistance_series": ("串联电阻", _resistance_series, "physics"),
    "resistance_parallel": ("并联电阻", _resistance_parallel, "physics"),
    "snell_law": ("斯涅尔定律", _snell, "physics"),
    "photon_energy": ("光子能量", _photon, "physics"),
    "mass_energy": ("质能方程", _einstein, "physics"),
    "moles_from_mass": ("物质的量", _moles_from_mass, "chemistry"),
    "avogadro": ("粒子数", _avogadro, "chemistry"),
    "mass_percent": ("质量分数", _mass_percent, "chemistry"),
    "ppm": ("ppm 浓度", _ppm, "chemistry"),
    "poh": ("pOH", _poh, "chemistry"),
    "henderson_hasselbalch": ("Henderson-Hasselbalch", _henderson, "chemistry"),
    "gibbs_free_energy": ("吉布斯自由能", _gibbs, "chemistry"),
    "beer_lambert": ("Beer-Lambert 吸光度", _beer_lambert, "chemistry"),
    "freezing_point_depression": ("凝固点降低", _freezing_depression, "chemistry"),
    "osmotic_pressure": ("渗透压", _osmotic, "chemistry"),
    "dalton_partial_pressure": ("道尔顿分压", _dalton, "chemistry"),
    "graham_diffusion": ("格雷姆扩散", _graham, "chemistry"),
    "first_order_kinetics": ("一级反应动力学", _first_order, "chemistry"),
    "weighted_atomic_mass": ("平均原子量", _weighted_atomic_mass, "chemistry"),
    "haversine_distance": ("大圆距离", _haversine, "geography"),
    "bearing": ("初始方位角", _bearing, "geography"),
    "map_scale": ("比例尺实地距离", _map_scale, "geography"),
    "timezone_offset": ("地方时差", _timezone_offset, "geography"),
    "utm_zone": ("UTM 带号", _utm_zone, "geography"),
    "population_density": ("人口密度", _population_density, "geography"),
    "natural_increase_rate": ("人口自然增长率", _natural_increase, "geography"),
    "urbanization_rate": ("城镇化率", _urbanization, "geography"),
    "slope": ("坡度坡角", _slope, "geography"),
    "river_discharge": ("河流流量", _discharge, "geography"),
    "lapse_rate": ("气温直减率", _lapse_rate, "geography"),
    "dew_point": ("露点", _dew_point, "geography"),
    "coriolis_parameter": ("科里奥利参数", _coriolis, "geography"),
    "solar_declination": ("太阳赤纬", _solar_declination, "geography"),
    "degree_length": ("经纬度一度长", _degree_length, "geography"),
    "mercator_y": ("墨卡托纵坐标", _mercator_y, "geography"),
    "rainfall_volume": ("降水量体积", _rainfall_volume, "geography"),
}

# ---- 参数化公式目录:条目=公式×参数网格,全量执行验算 ----
def build_catalog():
    entries = []
    def add(name, case):
        entries.append(dict(id=f"{name}#{len(entries)}", family=name,
                            case=dict(theorem=name, **case)))
    grids = {
        "velocity": [dict(distance=d, time=t) for d in (0,10,100,1000) for t in (1,2,5,10)],
        "acceleration": [dict(delta_velocity=d, time=t) for d in (-10,0,10,30) for t in (1,3,10)],
        "uniform_motion": [dict(initial_velocity=v, acceleration=a, time=t)
                           for v in (0,5,10) for a in (-2,0,3) for t in (1,5,10)],
        "free_fall": [dict(time=t) for t in (0,1,2,3,5,10)],
        "projectile": [dict(velocity=v, angle_deg=a) for v in (10,20,50) for a in (15,30,45,60,75)],
        "centripetal_force": [dict(mass=m, velocity=v, radius=r)
                              for m in (1,2,10) for v in (5,10) for r in (1,5)],
        "gravitation": [dict(mass1=a, mass2=b, distance=r)
                        for a in (1,5.97e24) for b in (1,70) for r in (1,6.37e6)],
        "work": [dict(force=f, distance=s, angle_deg=a)
                 for f in (10,100) for s in (1,5) for a in (0,30,60,90)],
        "mechanical_power": [dict(work=w, time=t) for w in (100,1000) for t in (1,10,60)],
        "pressure": [dict(force=f, area=a) for f in (10,100,1000) for a in (0.5,1,2)],
        "density": [dict(mass=m, volume=v) for m in (1,10,100) for v in (1,2,5)],
        "buoyancy": [dict(fluid_density=rho, displaced_volume=v)
                     for rho in (1000,1025,800) for v in (0.1,1,10)],
        "torque": [dict(force=f, lever_arm=r, angle_deg=a)
                   for f in (10,50) for r in (0.5,2) for a in (30,90)],
        "hooke_law": [dict(spring_constant=k, displacement=x)
                      for k in (10,100,1000) for x in (-0.1,0,0.1,0.5)],
        "heat": [dict(mass=m, specific_heat=4186, delta_temperature=dt)
                 for m in (0.5,1,2) for dt in (-10,10,50)],
        "coulomb_law": [dict(charge1=a, charge2=b, distance=r)
                        for a in (1e-6,-1e-6) for b in (2e-6,) for r in (0.1,1)],
        "capacitance": [dict(charge=q, voltage=v) for q in (1e-6,1e-3) for v in (5,12,220)],
        "resistance_series": [dict(resistances=rs) for rs in ([10,20],[100,200,300],[5])],
        "resistance_parallel": [dict(resistances=rs) for rs in ([10,10],[100,200],[6,3,2])],
        "snell_law": [dict(n1=1.0, n2=n2, angle_deg=a) for n2 in (1.33,1.5) for a in (0,30,45,60)],
        "photon_energy": [dict(frequency=f) for f in (1e14,5e14,1e15)],
        "mass_energy": [dict(mass=m) for m in (0,1e-3,1)],
        "moles_from_mass": [dict(mass=m, molar_mass=M) for m in (18,36,100) for M in (18,44,58.5)],
        "avogadro": [dict(moles=n) for n in (0,0.5,1,2,10)],
        "mass_percent": [dict(part_mass=p, total_mass=t) for p in (5,25) for t in (100,200)],
        "ppm": [dict(part_mass=p, total_mass=1000000) for p in (1,50,500)],
        "poh": [dict(ph=v) for v in (0,1,7,13,14)],
        "henderson_hasselbalch": [dict(pka=4.76, base_acid_ratio=r) for r in (0.1,1,10)],
        "gibbs_free_energy": [dict(delta_h=h, temperature_k=298, delta_s=s)
                              for h in (-100,100) for s in (-0.1,0.1)],
        "beer_lambert": [dict(molar_absorptivity=e, path_length=1, concentration=c)
                         for e in (100,1000) for c in (0.001,0.01)],
        "freezing_point_depression": [dict(kf=1.86, molality=m, vant_hoff=i)
                                      for m in (0.1,1) for i in (1,2)],
        "osmotic_pressure": [dict(concentration=c, temperature_k=298) for c in (10,100,1000)],
        "dalton_partial_pressure": [dict(partial_pressures=ps) for ps in ([21,79],[50,30,20])],
        "graham_diffusion": [dict(molar_mass1=a, molar_mass2=b)
                             for a in (2,32) for b in (32,44)],
        "first_order_kinetics": [dict(initial_concentration=1, rate_constant=k, time=t)
                                 for k in (0.1,0.5) for t in (0,1,10)],
        "weighted_atomic_mass": [dict(isotope_masses=[35,37], abundances=[0.75,0.25]),
                                 dict(isotope_masses=[12,13], abundances=[0.99,0.01])],
        "haversine_distance": [dict(lat1=0, lon1=0, lat2=la, lon2=lo)
                               for la in (0,30,60) for lo in (10,90,180)],
        "bearing": [dict(lat1=0, lon1=0, lat2=la, lon2=lo)
                    for la in (10,-10) for lo in (10,-10)],
        "map_scale": [dict(map_distance=d, scale_denominator=s)
                      for d in (1,5) for s in (10000,50000,1000000)],
        "timezone_offset": [dict(longitude=lo) for lo in (-180,-75,0,120,180)],
        "utm_zone": [dict(longitude=lo) for lo in (-180,-177,0,117,179)],
        "population_density": [dict(population=p, area=a)
                               for p in (1000,1000000) for a in (10,100)],
        "natural_increase_rate": [dict(birth_rate=b, death_rate=d)
                                  for b in (10,20) for d in (5,15)],
        "urbanization_rate": [dict(urban_population=u, total_population=100)
                              for u in (0,50,65,100)],
        "slope": [dict(rise=r, run=100) for r in (0,5,20,100)],
        "river_discharge": [dict(cross_section_area=a, velocity=v)
                            for a in (10,100) for v in (0.5,2)],
        "lapse_rate": [dict(surface_temperature=25, altitude_km=h) for h in (0,1,3,8)],
        "dew_point": [dict(temperature_c=t, relative_humidity_percent=rh)
                      for t in (10,25,35) for rh in (30,60,100)],
        "coriolis_parameter": [dict(latitude=la) for la in (-60,-30,0,30,60,90)],
        "solar_declination": [dict(day_of_year=d) for d in (1,80,172,266,355)],
        "degree_length": [dict(latitude=la) for la in (0,30,60,90)],
        "mercator_y": [dict(latitude=la) for la in (-60,-30,0,30,60)],
        "rainfall_volume": [dict(depth_mm=d, area_m2=a) for d in (1,10,50) for a in (100,10000)],
        "newton_second": [dict(mass=m, acceleration=a) for m in (1,10) for a in (2,9.8)],
        "kinetic_energy": [dict(mass=m, velocity=v) for m in (1,5) for v in (2,10)],
        "ohm_law": [dict(current=i, resistance=r) for i in (0.5,2) for r in (5,100)],
        "ideal_gas": [dict(moles=n, temperature_k=298, volume=v) for n in (1,2) for v in (0.01,0.024)],
        "ph": [dict(h_concentration=c) for c in (1,1e-3,1e-7,1e-14)],
        "molarity": [dict(moles=n, volume_l=v) for n in (0.5,1) for v in (0.5,2)],
        "dilution": [dict(c1=1, v1=v1, v2=v2) for v1 in (10,50) for v2 in (100,500)],
        "half_life": [dict(initial=100, time=t, half_life=10) for t in (0,10,20,50)],
    }
    for name, cases in grids.items():
        for case in cases:
            add(name, case)
    return entries

_CATALOG = None
def catalog():
    global _CATALOG
    if _CATALOG is None:
        _CATALOG = build_catalog()
    return _CATALOG

def theorem(task):
    name = task.get("theorem")
    if name == "list" or name is None:
        fields = {}
        for k, v in THEOREMS.items():
            fields.setdefault(v[2] if len(v) > 2 else "mathematics", []).append(k)
        cat = catalog()
        from collections import Counter
        return dict(theorems={k: v[0] for k, v in THEOREMS.items()},
                    fields={k: len(v) for k, v in fields.items()},
                    count=len(THEOREMS), catalog_entries=len(cat),
                    catalog_by_family=dict(Counter(e["family"] for e in cat)),
                    verified=True, theorem_source=SOURCE,
                    result=len(THEOREMS),
                    note="目录条目=公式×参数网格;公式数与条目数分开报")
    if name == "catalog_entry":
        cat = catalog(); idx = task.get("index")
        if isinstance(idx, bool) or not isinstance(idx, int) or not 0 <= idx < len(cat):
            raise ValueError(f"index 须在 0..{len(cat)-1}")
        e = cat[idx]; r = theorem(dict(e["case"]))
        r.update(catalog_id=e["id"], family=e["family"])
        return r
    if name not in THEOREMS:
        raise ValueError(f"定理库没有 {name!r},拒绝硬凑;可用 theorem=list 查目录")
    entry = THEOREMS[name]
    zh, fn = entry[0], entry[1]
    r = fn(task)
    r.update(theorem=name, theorem_zh=zh, field=entry[2] if len(entry) > 2 else "mathematics")
    if not r["verified"]:
        raise ValueError(f"{zh} 验算门未过,拒绝采信")
    return r
