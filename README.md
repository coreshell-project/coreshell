# CoreShell

CoreShell is an exact-execution runtime. The large model schedules: it understands, decomposes, picks cores, and explains. Exact execution goes to registered small cores, and their output passes a verifier gate before release. Out-of-domain tasks are refused plainly. No guessing, no answering in the core's place. Every call is logged and auditable.

Capability accumulates as the core library accumulates. Swap the scheduling model and the library stands; swap the host harness and only the adapter is rewritten.

Cores are added, revised and retired at runtime: the model proposes, the shell's verifier gate decides registration, the user retires. Revisions are new versions with rollback; retirement disables without erasing. See protocol section 9.

Website: https://coreshell-project.github.io/coreshell/ (English default, 中文 toggle)

[中文说明](README.zh.md)

## Core concepts

- **Core**: an interface role, not a provenance. Six provenances: code, lookup, compiled, trained, evolved, distilled.
- **Shell**: core install/remove, router, verifier gate, event log, profile core sets, permission boundary. Thin shell, thick cores.
- **Core lifecycle**: propose (model) → verify (shell gate) → register (new version) → deprecate (user). The library grows under verification, not by editing files.
- **Coreness**: share of executable subtasks completed by cores and passed by the verifier, in three tiers.
- **Shellness**: coverage of the shell's six pieces.
- **Three guarantee tiers**: code/lookup/compiled cores are 100% in-domain; trained/evolved/distilled cores report reliability only; at system level, whatever is wrong is said out loud.

## Documents

Full protocol: [PROTOCOL.md](PROTOCOL.md), v0.1 draft. Chinese version: [PROTOCOL.zh.md](PROTOCOL.zh.md).

## Status

Reference implementation in development. Protocol first, implementation to follow.

## License

Protocol text under MIT, see [LICENSE](LICENSE). Reference implementation license declared separately.
