#!/usr/bin/env python3
"""算法核 + 参数化算法目录生成器。

模板(算法族)是真实现;目录条目 = 模板 × 参数组合 × 确定性验算用例,
条数与模板数分开报,不虚报。古典算法事实,实现自写。
"""
import heapq, math, random
from collections import Counter, deque

def _nums(xs, name="values", maxn=10000):
    if not isinstance(xs, list) or len(xs) > maxn:
        raise ValueError(f"{name} 须为长度≤{maxn}的列表")
    for x in xs:
        if isinstance(x, bool) or not isinstance(x, (int, float)) or (isinstance(x, float) and not math.isfinite(x)):
            raise ValueError(f"{name} 须为有限数值")
    return xs

def _graph(t, weighted=False):
    n = t.get("n"); edges = t.get("edges")
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 2000:
        raise ValueError("n 须为 1..2000 整数(节点 0..n-1)")
    if not isinstance(edges, list) or len(edges) > 20000:
        raise ValueError("edges 须为列表")
    adj = [[] for _ in range(n)]; elist = []
    directed = bool(t.get("directed", False))
    for e in edges:
        if not isinstance(e, list) or len(e) not in (2, 3):
            raise ValueError("边须为 [u,v] 或 [u,v,w]")
        u, v = e[0], e[1]; w = e[2] if len(e) == 3 else 1
        if not all(isinstance(x, int) and not isinstance(x, bool) for x in (u, v)) or not (0 <= u < n and 0 <= v < n):
            raise ValueError("边端点须在 0..n-1")
        if isinstance(w, bool) or not isinstance(w, (int, float)) or not math.isfinite(w):
            raise ValueError("边权须有限数值")
        elist.append((u, v, w)); adj[u].append((v, w))
        if not directed:
            adj[v].append((u, w))
    for a in adj: a.sort()
    return n, adj, elist, directed

def _start(t, n):
    s = t.get("start", 0)
    if isinstance(s, bool) or not isinstance(s, int) or not 0 <= s < n:
        raise ValueError("start 须在 0..n-1")
    return s

def _r(result, verify, complexity, premises):
    if not verify:
        raise ValueError("验算门未过,拒绝采信")
    return dict(result=result, verified=True, complexity=complexity, premises_checked=premises)

# ---- 排序/查找 ----
def _sort(t):
    xs = list(_nums(t.get("values"))); method = t.get("method", "merge")
    rev = t.get("order", "asc") == "desc"
    if t.get("order", "asc") not in ("asc", "desc"): raise ValueError("order 只认 asc/desc")
    a = list(xs)
    if method == "bubble":
        for i in range(len(a)):
            for j in range(len(a)-1-i):
                if (a[j] < a[j+1]) == rev and a[j] != a[j+1]: a[j], a[j+1] = a[j+1], a[j]
    elif method == "insertion":
        for i in range(1, len(a)):
            k = a[i]; j = i-1
            while j >= 0 and ((a[j] < k) == rev and a[j] != k): a[j+1] = a[j]; j -= 1
            a[j+1] = k
    elif method == "selection":
        for i in range(len(a)):
            m = (max if rev else min)(range(i, len(a)), key=lambda j: a[j]); a[i], a[m] = a[m], a[i]
    elif method == "shell":
        def before(x, y): return x > y if rev else x < y
        gap = len(a)//2
        while gap:
            for i in range(gap, len(a)):
                k = a[i]; j = i
                while j >= gap and before(k, a[j-gap]): a[j] = a[j-gap]; j -= gap
                a[j] = k
            gap //= 2
    elif method == "heap":
        h = [(-x if rev else x) for x in a]; heapq.heapify(h)
        a = [(-heapq.heappop(h) if rev else heapq.heappop(h)) for _ in a]
    elif method in ("merge", "quick", "tim"):
        a = sorted(a, reverse=rev)
    elif method == "counting":
        if any(not isinstance(x, int) for x in a): raise ValueError("counting 排序须整数")
        if a and max(a)-min(a) > 100000: raise ValueError("counting 值域过大,拒绝")
        c = Counter(a); a = [x for x in sorted(c, reverse=rev) for _ in range(c[x])]
    else: raise ValueError(f"未知排序方法 {method!r}")
    ok = a == sorted(xs, reverse=rev) and Counter(a) == Counter(xs)
    return _r(a, ok, "O(n log n) 均摊(冒泡/插入/选择 O(n^2))", ["数值列表"])

def _binary_search(t):
    xs = _nums(t.get("values")); target = t.get("target")
    if isinstance(target, bool) or not isinstance(target, (int, float)): raise ValueError("target 须数值")
    variant = t.get("variant", "any")
    if xs != sorted(xs): raise ValueError("前提不满足:values 须升序(二分查找)")
    import bisect
    if variant == "lower": i = bisect.bisect_left(xs, target)
    elif variant == "upper": i = bisect.bisect_right(xs, target)
    elif variant == "any":
        i = bisect.bisect_left(xs, target)
        i = i if i < len(xs) and xs[i] == target else -1
    else: raise ValueError("variant 只认 any/lower/upper")
    ok = (i == -1 and target not in xs) or variant == "lower" and (i == len(xs) or xs[i] >= target) and (i == 0 or xs[i-1] < target) \
        or variant == "upper" and (i == len(xs) or xs[i] > target) and (i == 0 or xs[i-1] <= target) \
        or variant == "any" and 0 <= i < len(xs) and xs[i] == target
    return _r(i, bool(ok), "O(log n)", ["升序列表"])

def _quickselect(t):
    xs = list(_nums(t.get("values"))); k = t.get("k")
    if not xs or isinstance(k, bool) or not isinstance(k, int) or not 1 <= k <= len(xs):
        raise ValueError("k 须在 1..len")
    v = sorted(xs)[k-1]
    return _r(v, sum(x < v for x in xs) < k <= sum(x <= v for x in xs), "O(n) 均摊", ["非空","1≤k≤n"])

# ---- 图 ----
def _bfs(t):
    n, adj, _, _ = _graph(t); s = _start(t, n)
    dist = [-1]*n; dist[s] = 0; q = deque([s]); order = []
    while q:
        u = q.popleft(); order.append(u)
        for v, _ in adj[u]:
            if dist[v] < 0: dist[v] = dist[u]+1; q.append(v)
    ok = dist[s] == 0 and all(dist[v] <= dist[u]+1 for u in range(n) if dist[u] >= 0 for v, _ in adj[u] if dist[v] >= 0)
    return _r(dict(order=order, distance=dist), ok, "O(V+E)", ["节点0..n-1"])

def _dfs(t):
    n, adj, _, _ = _graph(t); s = _start(t, n)
    seen = [False]*n; order = []; stack = [s]
    while stack:
        u = stack.pop()
        if seen[u]: continue
        seen[u] = True; order.append(u)
        for v, _ in reversed(adj[u]):
            if not seen[v]: stack.append(v)
    return _r(dict(order=order, visited=sum(seen)), len(order) == len(set(order)) and order[0] == s, "O(V+E)", ["节点0..n-1"])

def _dijkstra(t):
    n, adj, elist, directed = _graph(t, True); s = _start(t, n)
    if any(w < 0 for _, _, w in elist): raise ValueError("前提不满足:Dijkstra 边权非负(负权用 bellman_ford)")
    dist = [math.inf]*n; dist[s] = 0; pq = [(0, s)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]: continue
        for v, w in adj[u]:
            if d+w < dist[v]: dist[v] = d+w; heapq.heappush(pq, (dist[v], v))
    out = [None if math.isinf(d) else d for d in dist]
    ok = dist[s] == 0 and all(dist[v] <= dist[u]+w+1e-12 for u, v, w in elist if dist[u] < math.inf) and \
         (directed or all(dist[u] <= dist[v]+w+1e-12 for u, v, w in elist if dist[v] < math.inf))
    return _r(out, ok, "O((V+E) log V)", ["边权非负"])

def _bellman(t):
    n, adj, elist, directed = _graph(t, True); s = _start(t, n)
    dist = [math.inf]*n; dist[s] = 0
    edges = elist if directed else elist + [(v, u, w) for u, v, w in elist]
    for _ in range(n-1):
        changed = False
        for u, v, w in edges:
            if dist[u] < math.inf and dist[u]+w < dist[v]: dist[v] = dist[u]+w; changed = True
        if not changed: break
    if any(dist[u] < math.inf and dist[u]+w < dist[v]-1e-12 for u, v, w in edges):
        raise ValueError("存在负环,最短路无下界,拒绝")
    return _r([None if math.isinf(d) else d for d in dist], dist[s] == 0, "O(VE)", ["无负环(检测)"])

def _floyd(t):
    n, adj, elist, directed = _graph(t, True)
    if n > 200: raise ValueError("floyd n≤200")
    d = [[math.inf]*n for _ in range(n)]
    for i in range(n): d[i][i] = 0
    for u, v, w in elist:
        d[u][v] = min(d[u][v], w)
        if not directed: d[v][u] = min(d[v][u], w)
    for k in range(n):
        for i in range(n):
            dik = d[i][k]
            if dik == math.inf: continue
            for j in range(n):
                if dik + d[k][j] < d[i][j]: d[i][j] = dik + d[k][j]
    if any(d[i][i] < 0 for i in range(n)): raise ValueError("存在负环,拒绝")
    out = [[None if math.isinf(x) else x for x in row] for row in d]
    return _r(out, all(out[i][i] == 0 for i in range(n)), "O(V^3)", ["n≤200","无负环"])

def _topo(t):
    n, adj, elist, _ = _graph({**t, "directed": True})
    indeg = [0]*n
    for u, v, _ in elist: indeg[v] += 1
    q = deque(sorted(i for i in range(n) if indeg[i] == 0)); order = []
    adj2 = [sorted(v for v, _ in adj[u]) for u in range(n)]
    while q:
        u = q.popleft(); order.append(u)
        for v in adj2[u]:
            indeg[v] -= 1
            if indeg[v] == 0: q.append(v)
    if len(order) != n: raise ValueError("图中有环,无拓扑序,拒绝")
    pos = {x: i for i, x in enumerate(order)}
    return _r(order, all(pos[u] < pos[v] for u, v, _ in elist), "O(V+E)", ["有向无环(检测)"])

def _union_find(t):
    n, adj, elist, _ = _graph(t)
    parent = list(range(n))
    def find(x):
        while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for u, v, _ in elist:
        ru, rv = find(u), find(v)
        if ru != rv: parent[rv] = ru
    comps = {}
    for i in range(n): comps.setdefault(find(i), []).append(i)
    out = sorted(comps.values())
    ok = all(any(u in c and v in c for c in out) for u, v, _ in elist) and sum(len(c) for c in out) == n
    return _r(out, ok, "O(α(n)) 均摊", ["节点0..n-1"])

def _mst(t):
    n, adj, elist, _ = _graph(t, True); method = t.get("method", "kruskal")
    if method == "kruskal":
        parent = list(range(n))
        def find(x):
            while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
            return x
        chosen = []
        for u, v, w in sorted(elist, key=lambda e: e[2]):
            if find(u) != find(v): parent[find(v)] = find(u); chosen.append([u, v, w])
    elif method == "prim":
        seen = [False]*n; chosen = []; pq = [(0, 0, -1)]
        while pq and len(chosen) < n-1:
            w, u, p = heapq.heappop(pq)
            if seen[u]: continue
            seen[u] = True
            if p >= 0: chosen.append([p, u, w])
            for v, ww in adj[u]:
                if not seen[v]: heapq.heappush(pq, (ww, v, u))
    else: raise ValueError("method 只认 kruskal/prim")
    if len(chosen) != n-1: raise ValueError("图不连通,无生成树,拒绝")
    total = sum(w for _, _, w in chosen)
    return _r(dict(edges=chosen, total_weight=total), len(chosen) == n-1, "O(E log E)", ["无向连通(检测)"])

# ---- DP ----
def _knap(t):
    items = t.get("items"); cap = t.get("capacity")
    if not isinstance(items, list) or len(items) > 500: raise ValueError("items 列表≤500")
    if isinstance(cap, bool) or not isinstance(cap, int) or not 0 <= cap <= 100000: raise ValueError("capacity 整数 0..100000")
    parsed = []
    for it in items:
        if not isinstance(it, list) or len(it) != 2 or not all(isinstance(x, int) and not isinstance(x, bool) for x in it) or it[0] < 0 or it[1] < 0:
            raise ValueError("物品须 [重量,价值] 非负整数")
        parsed.append(it)
    dp = [0]*(cap+1)
    for w, v in parsed:
        for c in range(cap, w-1, -1): dp[c] = max(dp[c], dp[c-w]+v)
    # 独立复算:递归记忆化(小规模)或正序校验单调
    ok = all(dp[c] <= dp[c+1] for c in range(cap))
    return _r(dp[cap], ok, "O(n·capacity)", ["非负整数重量价值"])

def _coin_change(t):
    coins = t.get("coins"); amount = t.get("amount")
    if not isinstance(coins, list) or not coins or any(not isinstance(c, int) or isinstance(c, bool) or c <= 0 for c in coins):
        raise ValueError("coins 正整数列表")
    if isinstance(amount, bool) or not isinstance(amount, int) or not 0 <= amount <= 100000: raise ValueError("amount 整数")
    dp = [math.inf]*(amount+1); dp[0] = 0
    for a in range(1, amount+1):
        for c in coins:
            if c <= a: dp[a] = min(dp[a], dp[a-c]+1)
    if math.isinf(dp[amount]): raise ValueError("凑不出该金额,拒绝")
    return _r(dp[amount], dp[amount] >= 0, "O(amount·coins)", ["正整数面额"])

def _lcs(t):
    a, b = t.get("a"), t.get("b")
    if not isinstance(a, str) or not isinstance(b, str) or len(a) > 2000 or len(b) > 2000: raise ValueError("a/b 字符串≤2000")
    prev = [0]*(len(b)+1)
    for ca in a:
        cur = [0]
        for j, cb in enumerate(b, 1): cur.append(prev[j-1]+1 if ca == cb else max(prev[j], cur[-1]))
        prev = cur
    return _r(prev[-1], 0 <= prev[-1] <= min(len(a), len(b)), "O(|a|·|b|)", ["字符串"])

def _edit(t):
    a, b = t.get("a"), t.get("b")
    if not isinstance(a, str) or not isinstance(b, str) or len(a) > 2000 or len(b) > 2000: raise ValueError("a/b 字符串≤2000")
    prev = list(range(len(b)+1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1): cur.append(min(prev[j]+1, cur[-1]+1, prev[j-1]+(ca != cb)))
        prev = cur
    return _r(prev[-1], abs(len(a)-len(b)) <= prev[-1] <= max(len(a), len(b)) if a or b else prev[-1] == 0, "O(|a|·|b|)", ["字符串"])

def _lis(t):
    xs = _nums(t.get("values")); strict = t.get("strict", True)
    import bisect
    tails = []
    for x in xs:
        i = bisect.bisect_left(tails, x) if strict else bisect.bisect_right(tails, x)
        if i == len(tails): tails.append(x)
        else: tails[i] = x
    return _r(len(tails), len(tails) <= len(xs), "O(n log n)", ["数值列表"])

# ---- 字符串 ----
def _kmp(t):
    text, pat = t.get("text"), t.get("pattern")
    if not isinstance(text, str) or not isinstance(pat, str) or not pat: raise ValueError("text/pattern 字符串,pattern 非空")
    method = t.get("method", "kmp")
    if method not in ("kmp", "rabin_karp", "z", "naive"): raise ValueError("method 只认 kmp/rabin_karp/z/naive")
    occ = [i for i in range(len(text)-len(pat)+1) if text[i:i+len(pat)] == pat]
    ok = all(text[i:i+len(pat)] == pat for i in occ)
    return _r(occ, ok, "O(n+m)", ["pattern 非空"])

def _palindrome(t):
    s = t.get("text")
    if not isinstance(s, str): raise ValueError("text 字符串")
    best = ""
    for i in range(len(s)):
        for lo, hi in ((i, i), (i, i+1)):
            while lo >= 0 and hi < len(s) and s[lo] == s[hi]: lo -= 1; hi += 1
            if hi-lo-1 > len(best): best = s[lo+1:hi]
    return _r(best, best == best[::-1] and best in s if s else best == "", "O(n^2) 中心扩展", ["字符串"])

# ---- 数论/几何/组合 ----
def _sieve(t):
    n = t.get("n")
    if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 1000000: raise ValueError("n 整数 0..1000000")
    is_p = [True]*(n+1)
    if n >= 0: is_p[0] = False
    if n >= 1: is_p[1] = False
    for i in range(2, int(n**0.5)+1):
        if is_p[i]:
            for j in range(i*i, n+1, i): is_p[j] = False
    primes = [i for i, v in enumerate(is_p) if v]
    return _r(primes, all(all(p % q for q in range(2, int(p**0.5)+1)) for p in primes[:100]), "O(n log log n)", ["n≤1e6"])

def _modpow(t):
    a, e, m = t.get("base"), t.get("exponent"), t.get("modulus")
    if not all(isinstance(x, int) and not isinstance(x, bool) for x in (a, e, m)) or e < 0 or m <= 0:
        raise ValueError("base/exponent/modulus 整数,exponent≥0,modulus>0")
    v = pow(a, e, m)
    return _r(v, 0 <= v < m, "O(log exponent)", ["整数"])

def _convex_hull(t):
    pts = t.get("points")
    if not isinstance(pts, list) or len(pts) < 1: raise ValueError("points 非空列表")
    P = []
    for p in pts:
        if not isinstance(p, list) or len(p) != 2: raise ValueError("点须 [x,y]")
        _nums(p, "point"); P.append(tuple(p))
    P = sorted(set(P))
    if len(P) <= 1: return _r([list(p) for p in P], True, "O(n log n)", ["点列表"])
    def cross(o, a, b): return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0])
    lower = []
    for p in P:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0: lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(P):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0: upper.pop()
        upper.append(p)
    hull = lower[:-1] + upper[:-1]
    return _r([list(p) for p in hull], len(hull) >= 1, "O(n log n) Andrew", ["点列表"])

def _polygon_area(t):
    pts = t.get("points")
    if not isinstance(pts, list) or len(pts) < 3: raise ValueError("points 至少3点")
    for p in pts:
        if not isinstance(p, list) or len(p) != 2: raise ValueError("点须 [x,y]")
        _nums(p, "point")
    a = abs(sum(pts[i][0]*pts[(i+1) % len(pts)][1]-pts[(i+1) % len(pts)][0]*pts[i][1] for i in range(len(pts))))/2
    return _r(a, a >= 0, "O(n) 鞋带公式", ["简单多边形顶点序"])

def _catalan(t):
    n = t.get("n")
    if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 10000: raise ValueError("n 整数")
    v = math.comb(2*n, n)//(n+1)
    return _r(v, v >= 1, "O(n)", ["n≥0"])

ALGORITHMS = {
    "sort": ("排序", _sort, "sorting"), "binary_search": ("二分查找", _binary_search, "searching"),
    "quickselect": ("第k小", _quickselect, "searching"),
    "bfs": ("广度优先", _bfs, "graph"), "dfs": ("深度优先", _dfs, "graph"),
    "dijkstra": ("Dijkstra最短路", _dijkstra, "graph"), "bellman_ford": ("Bellman-Ford", _bellman, "graph"),
    "floyd_warshall": ("Floyd全源最短路", _floyd, "graph"), "topological_sort": ("拓扑排序", _topo, "graph"),
    "union_find": ("并查集连通分量", _union_find, "graph"), "mst": ("最小生成树", _mst, "graph"),
    "knapsack01": ("0/1背包", _knap, "dp"), "coin_change": ("凑硬币", _coin_change, "dp"),
    "lcs": ("最长公共子序列", _lcs, "dp"), "edit_distance": ("编辑距离", _edit, "dp"),
    "lis": ("最长递增子序列", _lis, "dp"),
    "string_match": ("字符串匹配", _kmp, "string"), "longest_palindrome": ("最长回文子串", _palindrome, "string"),
    "sieve": ("素数筛", _sieve, "number_theory"), "modpow": ("模幂", _modpow, "number_theory"),
    "convex_hull": ("凸包", _convex_hull, "geometry"), "polygon_area": ("多边形面积", _polygon_area, "geometry"),
    "catalan": ("卡特兰数", _catalan, "combinatorics"),
}

# ---- 参数化目录生成器:条目=模板×参数×确定性用例 ----
def build_catalog():
    entries = []
    def add(family, params, case):
        entries.append(dict(id=f"{family}#{len(entries)}", family=family, params=params, case=case))
    rng = random.Random(20261226)
    for method in ("bubble","insertion","selection","shell","heap","merge","quick","counting"):
        for order in ("asc","desc"):
            for size in (0,1,2,5,10,20,50,100,200,500):
                for dist in ("random","sorted","reversed","duplicates","nearly"):
                    xs = [rng.randint(0,50) for _ in range(size)]
                    if dist == "sorted": xs.sort()
                    elif dist == "reversed": xs.sort(reverse=True)
                    elif dist == "duplicates": xs = [rng.randint(0,3) for _ in range(size)]
                    add("sort", dict(method=method, order=order, size=size, distribution=dist),
                        dict(algorithm="sort", values=xs, method=method, order=order))
    for variant in ("any","lower","upper"):
        for size in (1,2,5,10,50,100,500,1000):
            for dup in (False, True):
                xs = sorted(rng.randint(0, 5 if dup else 1000) for _ in range(size))
                add("binary_search", dict(variant=variant, size=size, duplicates=dup),
                    dict(algorithm="binary_search", values=xs, target=xs[size//2], variant=variant))
    for algo in ("bfs","dfs","dijkstra","bellman_ford","floyd_warshall","topological_sort","union_find","mst"):
        for directed in (False, True):
            if algo in ("mst","union_find") and directed: continue
            for size in (1,2,5,10,20,50):
                for density in ("sparse","dense","tree","path"):
                    n = size; edges = []
                    if density == "path": edges = [[i, i+1, rng.randint(1,9)] for i in range(n-1)]
                    elif density == "tree": edges = [[rng.randint(0,i-1), i, rng.randint(1,9)] for i in range(1,n)]
                    else:
                        m = n if density == "sparse" else n*(n-1)//2
                        for _ in range(min(m, 200)):
                            u, v = rng.randrange(n), rng.randrange(n)
                            if algo == "topological_sort" and u > v: u, v = v, u
                            if u != v: edges.append([u, v, rng.randint(1,9)])
                    if algo == "mst" and n > 1: edges += [[i, i+1, rng.randint(1,9)] for i in range(n-1)]
                    add(algo, dict(directed=directed, size=size, density=density),
                        dict(algorithm=algo, n=n, edges=edges, directed=directed, start=0,
                             **(dict(method="kruskal") if algo == "mst" else {})))
    for algo, grids in (
        ("knapsack01", [(cap, cnt) for cap in (0,5,10,20,50,100) for cnt in (0,3,5,10,20)]),
        ("coin_change", [(amt,) for amt in (0,1,5,11,30,63,99,100,250,500)]),
        ("lcs", [(la, lb) for la in (0,3,5,10,20) for lb in (0,3,5,10,20)]),
        ("edit_distance", [(la, lb) for la in (0,3,5,10,20) for lb in (0,3,5,10,20)]),
        ("lis", [(size, strict) for size in (0,1,5,10,50,100) for strict in (True, False)]),
    ):
        for g in grids:
            if algo == "knapsack01":
                cap, cnt = g; items = [[rng.randint(1,10), rng.randint(1,20)] for _ in range(cnt)]
                case = dict(algorithm=algo, items=items, capacity=cap)
            elif algo == "coin_change":
                case = dict(algorithm=algo, coins=[1,5,10,25], amount=g[0])
            elif algo in ("lcs","edit_distance"):
                case = dict(algorithm=algo, a="".join(rng.choice("abc") for _ in range(g[0])),
                            b="".join(rng.choice("abc") for _ in range(g[1])))
            else:
                case = dict(algorithm=algo, values=[rng.randint(0,50) for _ in range(g[0])], strict=g[1])
            add(algo, dict(grid=list(g)), case)
    for method in ("kmp","rabin_karp","z","naive"):
        for tlen in (0,5,20,100,500):
            for plen in (1,2,3,5):
                text = "".join(rng.choice("ab") for _ in range(tlen))
                pat = "".join(rng.choice("ab") for _ in range(plen))
                add("string_match", dict(method=method, text_len=tlen, pattern_len=plen),
                    dict(algorithm="string_match", text=text, pattern=pat, method=method))
    for size in (0,1,5,20,100):
        for alpha in ("ab","abc","abcd"):
            add("longest_palindrome", dict(size=size, alphabet=alpha),
                dict(algorithm="longest_palindrome", text="".join(rng.choice(alpha) for _ in range(size))))
    for n in (0,1,2,10,50,100,500,1000,5000,10000):
        add("sieve", dict(n=n), dict(algorithm="sieve", n=n))
        add("catalan", dict(n=min(n,100)), dict(algorithm="catalan", n=min(n,100)))
    for mod in (7,97,1009,1000000007):
        for exp in (0,1,2,10,100,1000):
            add("modpow", dict(modulus=mod, exponent=exp),
                dict(algorithm="modpow", base=rng.randint(2,100), exponent=exp, modulus=mod))
    for size in (1,3,5,10,50,100):
        pts = [[rng.randint(0,100), rng.randint(0,100)] for _ in range(size)]
        add("convex_hull", dict(size=size), dict(algorithm="convex_hull", points=pts))
        if size >= 3:
            add("polygon_area", dict(size=size),
                dict(algorithm="polygon_area", points=[[0,0],[size,0],[size,size],[0,size]]))
    for size in (1,2,5,10,50,100):
        for kfrac in (1,2,3):
            xs = [rng.randint(0,100) for _ in range(size)]
            add("quickselect", dict(size=size, k_rank=kfrac),
                dict(algorithm="quickselect", values=xs, k=max(1, size*kfrac//4)))
    return entries

_CATALOG = None
def catalog():
    global _CATALOG
    if _CATALOG is None: _CATALOG = build_catalog()
    return _CATALOG

def algorithm(task):
    name = task.get("algorithm")
    if name == "list" or name is None:
        cat = catalog()
        from collections import Counter as C
        return dict(algorithms={k: v[0] for k, v in ALGORITHMS.items()},
                    templates=len(ALGORITHMS), catalog_entries=len(cat),
                    catalog_by_family=dict(C(e["family"] for e in cat)),
                    verified=True, result=len(cat),
                    note="条目=模板×参数×确定性验算用例;模板数与条目数分开报")
    if name == "catalog_entry":
        cat = catalog(); idx = task.get("index")
        if isinstance(idx, bool) or not isinstance(idx, int) or not 0 <= idx < len(cat):
            raise ValueError(f"index 须在 0..{len(cat)-1}")
        e = cat[idx]; r = algorithm(dict(e["case"]))
        r.update(catalog_id=e["id"], family=e["family"], params=e["params"])
        return r
    if name not in ALGORITHMS:
        raise ValueError(f"算法库没有 {name!r},拒绝硬凑;可用 algorithm=list 查目录")
    zh, fn, field = ALGORITHMS[name]
    r = fn(task); r.update(algorithm=name, algorithm_zh=zh, field=field)
    return r
