# CoreShell

CoreShell is an exact-execution runtime. The large model schedules: it understands, decomposes, picks cores, and explains. Exact execution goes to registered small cores, and their output passes a verifier gate before release. Out-of-domain tasks are refused plainly. No guessing, no answering in the core's place. Every call is logged and auditable.

Capability accumulates as the core library accumulates. Swap the scheduling model and the library stands; swap the host harness and only the adapter is rewritten.

Cores are added, revised and retired at runtime: the model proposes, the shell's verifier gate decides registration, the user retires. Revisions are new versions with rollback; retirement disables without erasing. See protocol section 9.

Website: https://coreshell-project.github.io/coreshell/ (English default, 中文 toggle)

[中文说明](README.zh.md)

## Core concepts

- **Core**: an interface role, not a provenance. Seven provenances: code, lookup, compiled, trained, evolved, distilled, carved (circuit pruned out of a large model, zero training).
- **Shell**: core install/remove, router, verifier gate, event log, profile core sets, permission boundary. Thin shell, thick cores.
- **Core lifecycle**: propose (model) → verify (shell gate) → register (new version) → deprecate (user). The library grows under verification, not by editing files.
- **Coreness**: share of executable subtasks completed by cores and passed by the verifier, in three tiers.
- **Shellness**: coverage of the shell's six pieces.
- **Three guarantee tiers**: code/lookup/compiled cores are 100% in-domain; trained/evolved/distilled/carved cores report reliability only; at system level, whatever is wrong is said out loud.

## Documents

Full protocol: [PROTOCOL.md](PROTOCOL.md), v0.1 draft. Chinese version: [PROTOCOL.zh.md](PROTOCOL.zh.md).

## Reference implementation

Framework code is open source in [`src/`](src/): shell, router, verifier gate, event log, profiles, permissions, lifecycle, native protocol, MCP server/forwarder/import, HTTP/WebSocket binding, task graph, code mode, schema export, brief, trust posteriors, domain dose, coreness — plus the code/lookup/compiled cores, the lifecycle-registered SUDOKU and TILE_VERIFY cores, and CODE_SYNTH (program synthesis from input/output examples: DSL enumerative search over integers, conditionals, strings, list map/filter/fold and boolean predicates (comparisons, membership, palindrome, quantifiers, sortedness), held-out verifier gate with CEGIS, synthesis-library reuse with auto-extracted macros, CPU-sharded search; exact on the spec, generalization only as measured on held-out examples). Trained weights (evolved genomes, distilled student) and the genome wiring **are** included, so genome comparison calls run locally; default routing still uses the code cores. THEOREM registers 114 theorems/formulas across 8 fields (mathematics 25, physics 30, chemistry 20, geography 17, economics/finance 6, statistics 6, computer science 6, biology 4) plus a 382-entry parameterized catalog (formula × parameter grid, all verified) as a lookup/code core: premises checked and refused when unmet, conclusions re-verified; the mathematics catalogue is cross-checked against Lean Mathlib (Apache-2.0), other fields are classical formulas, implementation is original code. Three fixed-rule grammar cores join the library: CODE_GRAMMAR (14 rules for Python/JavaScript/Java/C/C++/Go/Rust/SQL syntax, identifiers, keywords, operator precedence, literals, comments; Python checked by real AST parsing, other languages by a labeled bracket/string/comment balance subset), EN_GRAMMAR (12 rules: verb forms, plurals, comparatives, articles, tense forms, negation, questions, pronouns, contractions) and ZH_GRAMMAR (10 rules: measure words, punctuation, 的/地/得, number reading, pinyin tone marks, simplified/traditional, 把/被 sentences, word order), with parameterized catalogs of 619 / 3,037 / 1,032 entries, all verified. ALGORITHM holds 23 algorithm templates (sorting, binary search, graph BFS/DFS/Dijkstra/Bellman-Ford/Floyd/topological/union-find/MST, DP knapsack/coin/LCS/edit/LIS, string matching, sieve/modpow, convex hull) plus a parameterized catalog of 1,454 entries (template × parameters × deterministic verifier case, all 1,454 verified; template and entry counts reported separately). The ANAGRAM word list is third-party public-domain data (dwyl/english-words, Unlicense; see `src/cores/anagram_words.LICENSE.txt`).

Run it (Python 3, numpy required; sandboxed Python lifecycle cores use bubblewrap `bwrap` on Linux; on macOS `sandbox-exec` Seatbelt is tried first and, when the system refuses it (verified on a real Mac, macOS 26.5: sandbox_apply Operation not permitted, rc=71), falls back to a restricted subprocess on rc=71, sandbox_apply refusal, or a signal kill (negative return code; verified on a real Mac via an MCP host process where Seatbelt did apply and the old profile blocked the Home-installed Python interpreter/stdlib, SIGABRT rc=-6 — the profile now allows the current interpreter's real path and stdlib read-only) (import allowlist, audit hook blocking file writes/sockets/subprocess, temp cwd, cleared env, rlimits — macOS refuses RLIMIT_AS, verified on the same real Mac, so the fallback has no address-space cap while CPU/file-size/fd limits and the audit hook still apply — 2s timeout) — weaker isolation than bwrap/Seatbelt, side-effect grading unchanged):

    cd src
    python3 ab_hub.py '{"op":"CALC","expr":"3+4*5"}'
    python3 ab_hub.py '{"op":"ASK","q":"go的过去式是什么"}'
    python3 cores/check_registry.py
    python3 cores/check_native_protocol.py
    python3 cores/check_lifecycle.py

MCP forwarder (recommended for resident MCP hosts): a host-launched MCP server is a long-lived process, so pulled code never reaches its memory without restarting the whole client. `cores/mcp_forwarder.py` holds no CoreShell logic — `tools/list` regenerates declarations in a fresh subprocess, `tools/call` POSTs to the local HTTP service. Start the service first, then point the host at the forwarder; after changing CoreShell code, restart only the HTTP service:

    python3 cores/http_ws_binding.py --caller operator --port 8766
    # MCP config: command python3, args [cores/mcp_forwarder.py]
    # endpoint env CORESHELL_ENDPOINT (default http://127.0.0.1:8766), token env CORESHELL_TOKEN

62 registered cores, 44 tool declarations. Protocol first: implementation code does not go into the protocol text.

## License

Protocol text under MIT, see [LICENSE](LICENSE). Reference implementation code under MIT + NO CLAUDE (MITNC-1.0), see [LICENSE-CODE](LICENSE-CODE); third-party data keeps its own license as noted above.
