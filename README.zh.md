# 核壳 CoreShell

核壳是一套精确执行运行时。大模型当调度，负责理解、拆题、选核、表达。精确执行交给登记在册的小核，核的输出过验算门才放行。域外任务明确拒绝，不猜、不代答。全程事件日志可审计。

能力积累等于核库积累。换调度模型，核库不动。换宿主 harness，只重写适配层。

核能在运行中增、改、停：模型提议，壳的验算门决定登记，用户决定停用。改核升版本可回滚，停用只禁用不抹除。见协议第 9 节。

## 核心概念

- **核 core**：接口角色，不是来源。七类来源：代码核、查表核、编译核、训练核、进化核、蒸馏核、抽取核（从大模型剪枝抽电路，零训练）。
- **壳 shell**：核的装卸、路由器、验算门、事件日志、profile 核组合、权限边界。壳薄核厚。
- **核生命周期**：提议（模型）→ 验算（壳的门）→ 登记（新版本）→ 停用（用户）。核库在验证下生长，不靠直接改文件。
- **coreness（核化率）**：可执行子任务中由核完成且验算通过的比例，分精确核、近似核、未完成三档报。
- **shellness（壳完备度）**：壳六件的覆盖程度。
- **保证分三层**：代码/查表/编译核域内 100%；训练/进化/蒸馏/抽取核只报可靠性；系统级不对就明说。

## 文档

协议全文见 [PROTOCOL.zh.md](PROTOCOL.zh.md)，当前版本 v0.1（草案）。英文版 [PROTOCOL.md](PROTOCOL.md)。

## 参考实现

框架代码已在 [`src/`](src/) 开源：壳、路由器、验算门、事件流、profile、权限、生命周期、原生协议、MCP server/转发器/导入、HTTP/WebSocket 绑定、任务图、code mode、schema 导出、brief、trust 后验、domain dose、coreness，外加代码/查表/编译核、生命周期登记的 SUDOKU、TILE_VERIFY 核，与 CODE_SYNTH 程序合成核（给输入输出例子，DSL 枚举搜索合成程序：整数、条件分支、字符串、列表 map/filter/fold、布尔谓词（比较/成员/回文/全称量词/有序），未见例验算门加 CEGIS 反例重搜，合成库复用加自动抽宏，CPU 分片并行搜索；规格例 exact，泛化只按未见例实测）。训练权重（进化基因组、蒸馏学生）与基因组接线**已包含**，基因组对照调用本地可跑，默认路由仍走代码核。THEOREM 定理核登记 114 条定理/公式，覆盖 8 个领域（数学 25、物理 30、化学 20、地理 17、经济金融 6、统计 6、计算机 6、生物 4）加参数化目录 382 条（公式×参数网格，全量验算）为查表代码核：前提校验不满足拒绝，结论复算验算；数学目录对照 Lean Mathlib（Apache-2.0），其他领域为古典公式，实现自写。新增三个固定规则语法核：CODE_GRAMMAR（14 规则，Python/JavaScript/Java/C/C++/Go/Rust/SQL 语法、标识符、关键字、运算符优先级、字面量、注释；Python 用 ast 真解析，其余语言括号/字符串/注释平衡子集如实标）、EN_GRAMMAR（12 规则：动词词形、复数、比较级、冠词、时态、否定、疑问、代词、缩写）、ZH_GRAMMAR（10 规则：量词、标点、的/地/得、数字读法、拼音标调、简繁对照、把/被字句、语序），参数化目录 619 / 3,037 / 1,032 条全量验算。ALGORITHM 算法核登记 23 个算法模板（排序、二分、图 BFS/DFS/Dijkstra/Bellman-Ford/Floyd/拓扑/并查集/MST、DP 背包/凑币/LCS/编辑距离/LIS、字符串匹配、素数筛/模幂、凸包）加参数化目录 1,454 条（模板×参数×确定性验算用例，1,454 条全量验算；模板数与条目数分开报）。ANAGRAM 词表是第三方公共领域数据（dwyl/english-words，Unlicense，见 `src/cores/anagram_words.LICENSE.txt`）。

运行（Python 3，需 numpy；沙箱 Python 生命周期核 Linux 用 bubblewrap `bwrap`；macOS 先试 `sandbox-exec` Seatbelt，系统拒绝时自动回退受限子进程（真 Mac 实测 macOS 26.5 sandbox_apply Operation not permitted rc=71；MCP 宿主进程里 Seatbelt 真生效时旧 profile 挡 Home 下 Python 解释器/标准库致 SIGABRT rc=-6，profile 现放行当前解释器真实路径与标准库只读，回退条件覆盖负返回码；import 白名单、audit hook 拦写文件/联网/子进程、临时 cwd、环境清空、rlimit——macOS 拒绝 RLIMIT_AS（同台真 Mac 实测），回退模式无地址空间上限，CPU/文件大小/fd 上限与 audit hook 照旧——2 秒超时），隔离弱于 bwrap/Seatbelt，副作用分级照旧）：

    cd src
    python3 ab_hub.py '{"op":"CALC","expr":"3+4*5"}'
    python3 cores/check_registry.py
    python3 cores/check_native_protocol.py
    python3 cores/check_lifecycle.py

MCP 转发器（常驻 MCP 宿主推荐）：宿主拉起的 MCP server 是常驻进程，pull 的新代码进不了它的内存，不重启整个客户端就用不上旧代码。`cores/mcp_forwarder.py` 不含 CoreShell 逻辑——`tools/list` 每次子进程现读生成声明，`tools/call` POST 到本地 HTTP 服务。先起服务，再把宿主配置指向转发器；改 CoreShell 代码只需重启 HTTP 服务：

    python3 cores/http_ws_binding.py --caller operator --port 8766
    # MCP 配置: command python3, args [cores/mcp_forwarder.py]
    # 端点环境变量 CORESHELL_ENDPOINT（默认 http://127.0.0.1:8766），token 环境变量 CORESHELL_TOKEN

登记 62 核、44 工具声明。协议先行：实现代码不进协议文本。

## 许可证

协议文本 MIT，见 [LICENSE](LICENSE)。参考实现代码 MIT + NO CLAUDE（MITNC-1.0），见 [LICENSE-CODE](LICENSE-CODE)；第三方数据保留其原许可证，见上。
