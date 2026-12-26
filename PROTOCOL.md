# CoreShell Protocol v0.1

[中文版](PROTOCOL.zh.md)

- Maintainer: CoreShell Project
- Status: draft; fields may change, changes recorded in the changelog
- License: protocol text under MIT; reference implementation licensed separately
- Changelog: v0.1 initial release — core provenance classes, registry format, interface contract, verifier gate, routing, event stream, metrics, admission thresholds, adapter layer, and extension-domain clauses

CoreShell is an exact-execution runtime. The large model schedules: it understands, decomposes, picks cores, and explains. Exact execution goes to registered small cores, and their output passes a verifier gate before release. Out-of-domain tasks are refused plainly. No guessing, no answering in the core's place. Every call is logged and auditable.

Capability accumulates as the core library accumulates. Swap the scheduling model and the library stands; swap the host harness and only the adapter is rewritten.

## 1. Cores and provenance

A core is an interface role, not a provenance. Anything registered in the library, with a clear interface and output behind a verifier gate, can be a core. Provenance is a prefix, recorded in the registry's `provenance` field:

| Provenance | How it is made | Guarantee |
|---|---|---|
| Code core `code` | Deterministic program written by a human or a model | 100% in-domain |
| Lookup core `lookup` | Registered data tables; abstains on a miss | 100% in-domain |
| Compiled core `compiled` | A model writes a known algorithm into small-model weights | 100% in-domain; one-step transition verified |
| Trained core `trained` | Small model trained by gradient descent | Approximate; reliability reported |
| Evolved core `evolved` | Weights searched by mutation, grafting, selection (genome cores) | Approximate; reliability reported |
| Distilled core `distilled` | Trained to copy a large model's behavior | Approximate; agreement rate reported |
| Carved core `carved` | Circuit pruned out of a large model; neurons selected by example traces, zero training | Approximate; reliability and verifier interception reported |

The term "core model" is banned; it does not say whether it means the core or the model.

Guarantees come in three tiers and must not be conflated. Code, lookup, and compiled cores promise perfection inside their registered domain. Trained, evolved, distilled, and carved cores report reliability numbers and verifier interception rates only; they never promise perfection. A carved core's known failure mode is out-of-domain looping without abstention (the backbone still reaches for circuits that were pruned away); it must sit behind the verifier gate with out-of-domain refusal, weak ones labeled trust low and left unwired until out-of-domain behavior passes. The system-level guarantee is not "always right" but "wrong out loud": failed verification is refused, out-of-domain is refused, weak cores carry a trust label.

## 2. Registry format

One registry entry per core. The reference implementation's registry.json registers 65 cores in this format.

- `id`: core name, unique across the library, e.g. COPY, CALC, QUOTE.
- `provenance`: one of the seven classes (code / lookup / compiled / trained / evolved / distilled / carved).
- `domain`: applicable domain, with input range and constraints stated. Out-of-domain input must be refused.
- `interface`: `input`, `output`, `state`, `halt`, plus a runnable `example_task`. `state` states whether state persists across calls; `halt` states return and refusal conditions.
- `verifier`: verification method — property check, verbatim comparison, randomized differential test, or salt test — named explicitly.
- `reliable`: reliability basis. Exact cores state the grounds for in-domain perfection; approximate cores state measured numbers, seed counts, and methodology.
- `credit`: credit label. Code core, genome, lookup, and the model's own hand are labeled separately and never impersonate each other.
- `version`, `enabled`, `dependencies`: version, install/remove switch, dependency files or weights.
- `default_route` and counterpart: when one op has both an exact and an approximate core, routing defaults to the exact core; the approximate core stays as a counterpart and can be requested explicitly.

A registry entry is not documentation; it is an executable contract. A checker invokes every core's `example_task` for real, and registration is valid only when all pass.

## 3. Interface contract

A call is a structured task containing at least `op` and the input fields the core's interface declares. A return contains at least `ok`, the result, `source` (credit label), and `trust`. Failure returns `ok=false` with a refusal reason, never a guessed value.

Four hard rules:

1. Out-of-domain refusal. Input beyond the registered domain, missing fields, or wrong types are refused with an explanation, never approximated.
2. Abstain on a miss. A lookup core that cannot find a key abstains; it does not invent entries.
3. No silent fallback. A failed exact core is never quietly swapped for an approximate core or the model's own arithmetic; any fallback must label the change of source explicitly.
4. Verifiable transcription. When the scheduling model encodes a task into core input, the encoding must be checkable by type and domain constraints. A bad encoding makes the core solve the wrong problem exactly; that error class is counted separately as transcription error rate.

## 4. Verifier gate

Core output is verified before release. The method follows the registry entry: property checks (the result satisfies the properties it should), verbatim comparison (quote cores verify `source[start:end]==quote`), randomized differential tests against an independent implementation, and salt tests (out-of-distribution and adversarial inputs).

Output that fails verification reaches neither the user nor the scheduling model for relaying. The verifier gate is implemented inside the shell, never entrusted to the host harness or the scheduling model's discretion. When an adapter mounts the library into an external harness, the gate travels with the adapter; the model has no way around it.

## 5. Routing

The router classifies tasks and dispatches them to cores. Rule-based classification comes first; when classification confidence is insufficient, refuse or ask rather than forcing a task onto a core. Open-ended tasks (chat, writing, translation, explanation) are outside the core domain: refuse plainly and point to the way out; cores do not impersonate completion.

When several cores serve one op, routing follows the registered `default_route`. An approximate core whose trust is below threshold is not wired in: registered but not routed to, until evidence suffices.

## 6. Event stream

Every call records one append-only event, JSON Lines, schema v1 fields:

`v, seq, ts, type, op, core_id, route, source, ok, verified, trust, error_kind, latency_ms`

`route` is labeled at dispatch time (code / genome / lookup / router / rejected), never guessed from the result afterwards. Events are only appended, never rewritten. A failed event write must not take down the core call itself.

The event stream is the sole data source for audit and metrics. Calls without event labels do not count toward metrics, and history is never backfilled by invention.

## 7. Metrics

Coreness: the share of executable subtasks completed by cores and passed by the verifier, reported in three tiers. The exact tier is successful code/lookup routing; the approximate tier is successful evolved/trained/distilled/carved routing; the rest is unfinished (refused, failed verification, unknown op). Four companion numbers are mandatory: route hit rate, verifier pass rate, fallback/refusal rate, transcription error rate. Reporting coreness without them rewards stuffing tasks into cores.

Shellness: coverage of the shell's six pieces — core install/remove, router, verifier gate, event log, profile core sets, permission boundary.

Coreness measures structure, not achievement. In external comparisons it is reported alongside task success rate and cost, never as a standalone claim of superiority. Self-test and batch-verification traffic is not workload; metric reports must state the traffic composition.

## 8. Admission thresholds

New cores are admitted on end-to-end reliability, not single-round score gains. Verification by provenance:

- Code cores: randomized differential self-tests plus out-of-domain refusal checks; all must pass.
- Lookup cores: data source registered; abstain-on-miss measured.
- Compiled cores: one-step transition function verified, then long-horizon execution checked for drift.
- Trained and evolved cores: pre-registered adoption line, fresh-seed recheck, salt tests passed. One round over the line does not count.
- Distilled cores: agreement rate with the teacher and out-of-distribution behavior reported.
- Carved cores: same reliability and out-of-distribution reporting as distilled cores, plus an out-of-domain behavior test — out-of-domain input must be refused or intercepted by the verifier gate, with looping/non-abstention rate measured and registered; failing that, trust low and unwired. Registration states the parent model, pruning ratio, and trace source.

Insufficient evidence means no admission and no wiring. A core's trust updates as a posterior: verifier passes, interceptions, and salt-test results in the event stream continuously revise the reliability estimate; the router picks cores by posterior, and cores intercepted too often are down-weighted or disabled.

## 9. Core lifecycle: add, revise, retire is a core capability

The core library is not a fixed set of functions. One of CoreShell's core capabilities is that the scheduling model can add and revise cores at runtime, the shell verifies and registers them, and the user retires them — capability accumulates as the library accumulates, and every accumulation passes a gate, leaves a ledger entry, and can be rolled back. Authority is split and fixed:

- **Proposal rights belong to the scheduling model** (operator/owner may propose; viewer/external are refused): a proposal carries a manifest (id/op, domain, interface, verifier cases, provenance, side_effect, role, domain_dose) plus an implementation. Identity comes only from launch arguments; self-reported caller/grants in a message are refused as privilege escalation.
- **Registration rights belong to the shell's verifier gate**: verify automatically runs manifest completeness, name-collision checks, in-domain cases, out-of-domain refusals, salt tests (perturbed inputs must not echo the expected answer), side-effect behaviour consistency, and performance limits, with a structured report on disk naming every failed check. Nothing registers unless verify fully passes; the model cannot edit the library around the gate. Exact cores need proof-grade cases; approximate cores report reliability numbers and never promise a perfect score.
- **Retirement rights belong to the user** (owner): deprecate disables without erasing — schemas stop exporting the core, calls are refused naming the deprecated version, and old versions and event history remain.
- **Revisions are new versions**: a new implementation of the same op registers as a new version, old versions stay available for rollback, and trust posteriors are isolated by (op, route, version) so old evidence never impersonates a new version. The event stream records lifecycle events (propose/verify/register/deprecate/rollback, with caller, version, proposal hash).
- **Task-level version pinning**: task graphs and code mode snapshot the versions of the cores they touch at start (version_snapshot; lifecycle cores record version/enabled/safety_epoch, static cores record registry version/enabled) and pin the whole task to that snapshot — registering a new version mid-task does not affect the running task, only new tasks see it; single calls resolve the current version. Safety exception: deprecate and rollback are the owner's stop-loss actions and take effect immediately (they bump safety_epoch); a pinned task's later calls then follow current state — deprecation refuses explicitly and pinning never bypasses it, rollback runs the rolled-back version marked safety_override. Task results, node artifacts and the event stream carry version_snapshot, the actual core_version and pinned markers; checkpoints carry the snapshot so resumes never switch versions. Snapshots are generated only by the shell; caller-supplied snapshots/pins are refused, so old versions cannot be forged.
- **Side-effect-tiered registration**: none/read cores may auto-register after verify; reversible_write needs owner approval or an explicit grant; irreversible_write/physical always need explicit owner approval, never automatic.
- **Implementation forms and safety boundary**: declarative lookup tables (table) and restricted arithmetic expressions (expr) execute no code; Python implementations never run inside the shell process — every verify and call runs in a sandboxed subprocess (no network, read-only filesystem, temp directory, resource and timeout limits, import allowlist), and without a sandbox the form is declared unsupported. Arbitrary binaries, network services and resident processes are not supported and are not pretended to be. The external MCP surface does not expose the lifecycle; add/revise/retire goes through the native protocol (core_propose/core_verify/core_register/core_deprecate/core_rollback/core_list_versions) or the CLI, through the same permission gate.

## 10. Adapter layer

External harnesses (dsh, Claude Code, Codex, and the like) are optional hosts only. An adapter mounts the core library into the host; library and shell stay independent. Successful integration means contract tests run twice: the same suite in the native CoreShell shell and in the host adapter, results matching item by item.

The host's model does not decide whether to call a core or whether to trust core output. Routing and verification live in the shell; the host provides exploration, editing, browser, and other peripheral capabilities.

## 11. Reference implementation status

The reference implementation evolves with the protocol; status is labeled as it is, plans are not written as done:

- Library of 65 cores: 20 evolved, 42 code/lookup, 1 compiled (BINADD binary-addition carry, hand-written weights, source=compiled_core, exact/calc profiles admit it), 1 distilled (DISTILL_SIN synthetic sine-rule classification, student MLP learns only the teacher's soft outputs, approximate, verified=None, low-confidence abstention, excluded from exact/calc), 1 trained perception core (OCR: RapidOCR PP-OCRv4 mobile Chinese/English, ~16MB models, Apache-2.0, approximate, verified=None, low-confidence refusal, excluded from exact; weights not bundled, optional dependency), 1 router. Interfaces registered per core; checker passes 65/65.
- Event stream schema v1 landed; coreness is computable. Historical logs without route labels are not backfilled.
- Shell's six pieces complete: registry with install/remove, version and dependency fields; router; verifier gate; event log; five profile core sets; permission boundary with side-effect tiers. Code-mode orchestration landed: one program, up to 32 core calls, later steps referencing earlier results, profile and permissions propagating from the program level only.
- Reliability posteriors landed: one Beta posterior per (op, route, version), updated by verifier outcomes in the event stream; out-of-domain, profile, and permission refusals do not count as failures. Below n=8 no routing advice is given, and guarantee-layer code/lookup cores are never demoted by an empirical posterior. Each core registers a three-tier domain dose (in-domain / edge / out-of-domain); every call result and event carries its domain_zone. A read-only brief entry point summarizes registry, event distribution, posteriors, and ledger entries before any core or routing change. Checks: trust 14/14, domain dose 25/25, brief 14/14, older suites unbroken.
- First piece of multi-model access landed: the registry auto-generates generic/OpenAI/Anthropic/Gemini function-calling tool declarations (65 registrations deduplicated to 47 tools, profile filtering in the same terms); swapping the scheduling model changes only the declaration format, the library stands. Adapter contract tests run twice pass on the reference stdio adapter (18 cases item-identical native vs adapter, 20/20 with malformed-input cases); real hosts such as dsh or Claude Code are not integrated yet and reuse the same suite when they are.
- Task-graph executor landed: DAG nodes dispatch to cores or to large models (adapter registry; no adapter means plain refusal, never answering in its place), artifacts registered with hash and producer, acceptance gates, explicit fallbacks, budget stop, checkpoint resume, coreness per node. Real model adapters, parallel execution and posterior-based dispatch are not done yet.
- MCP server adapter landed (the outbound side of section 15): stdio JSON-RPC with initialize/ping/tools/list/tools/call, declarations generated from the same registry source as the schemas (47 tools), calls entering the hub with the verifier gate, refusal semantics and credit labels travelling along; identity comes only from launch arguments, and privilege escalation or undeclared arguments are rejected at the protocol layer. Verified against our own stdio surface; no real MCP client has connected yet. A forwarder variant (cores/mcp_forwarder.py) holds no shell logic: declarations regenerate in a fresh subprocess per tools/list and calls POST to the local HTTP binding, so a resident MCP host picks up code changes by restarting only the HTTP service, not the client; identity still comes from the HTTP service launch arguments, self-reported identity in arguments is refused at the protocol layer, check_mcp_forwarder.py 9/9. The inbound side has landed: external MCP tools register as tool-layer cores, side-effect tier must be declared or import is refused, permission gate and schema validation run before the call, results are verified only with a verifier wrapper and otherwise labeled unverified_external, task-graph tool nodes count separately from coreness. Loopback-checked 23/23; no real third-party server connected yet.
- First compiled core registered and wired: a binary-addition carry core, weights hand-written and never trained, verified by exhaustive one-step transitions and a 4096-bit carry chain, called behind a big-integer verifier gate and credited as a compiled core. The library now holds 65 cores (code 33, evolved 20, lookup 9, compiled 1, distilled 1, trained 1) and 47 tool declarations; the newest lookup core is ANAGRAM, exhaustive English word search over a 370,079-word list (dwyl/english-words, Unlicense), exact against the registered list, no promise outside it. The first distilled core is registered and wired (DISTILL_SIN; its teacher is a synthetic-rule MLP, not a large model — a real large-model teacher swaps in through the same pipeline once a host/adapter is chosen); the first trained core is OCR (perception, see above). CODE_SYNTH is wired as a code core: input/output examples in, DSL enumerative search synthesizes a program (integer arithmetic, comparison/parity-guarded conditionals, string primitives, list map/filter/fold/prefix sums, and boolean predicates — comparisons, membership, parity/divisibility, palindrome, universal quantifiers, sortedness, composed with not/and/or; boolean is output-only), every spec example re-executed behind the verifier gate, held-out examples measured with CEGIS counterexample re-search, synthesized subprograms reused from the synthesis library with frequent subtrees auto-extracted as macros on registration, integer search shardable across CPUs by top-level operator; exact on the spec, generalization claimed only as measured on held-out inputs (1593/1593 on the new task group, 1271/1271 on predicates), out-of-DSL refused (check_code_synth_core.py 44/44). THEOREM registers 114 theorems/formulas across 8 fields (mathematics 25, physics 30, chemistry 20, geography 17, economics/finance 6, statistics 6, computer science 6, biology 4) plus a 382-entry parameterized catalog (formula × parameter grid, all verified) as a lookup core (premises checked, unmet premises refused, conclusions re-verified; mathematics catalogue cross-checked against Lean Mathlib, Apache-2.0, original implementation, check_theorem_core.py 55/55). Three fixed-rule grammar cores are registered: CODE_GRAMMAR (14 programming-language rules over Python/JavaScript/Java/C/C++/Go/Rust/SQL — syntax, identifiers, keywords, operator precedence, literals, comments; Python by real AST parsing, other languages by a labeled bracket/string/comment balance subset; 619-entry catalog), EN_GRAMMAR (12 English rules — verb forms, plurals, comparatives, articles, tense forms, negation, questions, pronouns, contractions; 3,037-entry catalog) and ZH_GRAMMAR (10 Chinese rules — measure words, punctuation, 的/地/得, number reading, pinyin tone marks, simplified/traditional, 把/被 sentences, word order; 1,032-entry catalog), all catalog entries verified (check_grammar_core.py 24/24). ALGORITHM registers 23 algorithm templates plus a parameterized catalog of 1,454 entries (template × parameters × deterministic verifier case; all entries verified, counts reported separately; check_algorithm_core.py 21/21). OCR registers as a trained perception core: image to text via RapidOCR PP-OCRv4 mobile (~16MB models, Apache-2.0, optional dependency, weights not bundled), clean rendered Chinese/English sample lines at character accuracy 1.0, low-confidence and no-text inputs refused, verified=None (check_ocr_core.py 10/10). GAOKAO registers fixed exam question types (38 templates, 1,167 verified sample catalog) and ZH_VOCAB a Chinese vocabulary lookup (349,045 words, 25,583 idioms; check_exam_vocab.py 16/16).

- Core lifecycle interface landed (section 9, 2026-12-26): cores/lifecycle.py four steps propose/verify/register/deprecate plus rollback/list-versions, CLI and native-protocol core_* messages under the same permission gate, not exposed over MCP. Implementation forms: declarative table/expr, and Python in a sandboxed subprocess (Linux bwrap; macOS sandbox-exec Seatbelt first, falling back to a restricted subprocess when the system refuses sandbox_apply (verified on a real Mac macOS 26.5 rc=71) or the runner is signal-killed (negative return code; verified via an MCP host process where Seatbelt applied and the old profile blocked the Home-installed interpreter/stdlib, SIGABRT rc=-6; the profile now allows the current interpreter's real path and stdlib read-only) — with import allowlist, audit hook blocking writes/sockets/subprocess, temp cwd, cleared env, resource/timeout limits — macOS refuses RLIMIT_AS (verified on the same real Mac), so the fallback has no address-space cap, other rlimits and the audit hook unchanged; restricted isolation is weaker than bwrap/Seatbelt, side-effect grading unchanged, physical/irreversible still owner-approved). Viewer proposals, self-reported privilege, name collisions, hard-coded answers, file-writing/networking/infinite-loop implementations, and physical cores without owner approval are all measured as blocked. Self-check check_lifecycle.py 48/48 (isolated temp registry/store; full regression intact. Trust posteriors are now isolated by (op, route, version). The first core registered into the production library through the lifecycle interface is SUDOKU (2026-12-26: proposed by the operator, verify cases/rejections/salt all passed, none side effect auto-registered as v1; MRV constraint propagation plus backtracking, uniqueness counted to 2, no-solution refused; library 54 to 55 cores, tools 36 to 37).

## 12. Extension domains: code, video, film, games, robotics

The protocol so far governs single exact calls. Writing code, generating video, making films and games, and putting robots to work change the task shape: long-horizon, multi-step, outputs are files and world state, side effects exist, and robotics has physical consequences. The protocol adds five layers; the definition of a core does not change, the shapes of tasks and verification do.

### 12.1 Core roles

Beyond the seven provenances, cores are also classed by role, combinable with provenance labels:

- Generative cores: produce artifacts such as code, imagery, sound, levels. Output is not right-or-wrong but pass-or-fail acceptance. Registration states the acceptance method, never in-domain perfection.
- Perception cores: turn the world into structured state, e.g. block judging, scene understanding, sensor readings. Output carries confidence; low confidence refuses or escalates, never guesses.
- Actuator cores: change the external world, e.g. write files, run commands, drive motors. Must carry side-effect tier and permission declarations; see 11.4.

Judge-style small models are perception cores combined with generative acceptance: they do not produce content, they verify it.

### 12.2 Task layer

Single calls rise to tasks: a task has an id, a goal, a budget (time, compute, cost), and checkpoints. Tasks decompose into a subtask graph (DAG); nodes are core calls or subtasks, edges are data dependencies. Code-mode orchestration is the program form of the task graph.

Each node produces an artifact, registered with path or handle, hash, producing core, input hash, and acceptance result. Artifacts are reproducible and rollback-able. Long tasks resume from checkpoints after interruption; accepted nodes are not rerun.

### 12.3 Verification, extended

The verifier gate changes shape by domain; the principle does not: verify before release, say failures out loud.

- Code: test suites, type checks, reproduction scripts. All green before release; the tests themselves are version-registered.
- Video/film: frame checks (faces, hands, text, seams), duration and format, audio-video sync, judge-core scoring. Generative cores produce multiple candidates; acceptance picks the best; rejected candidates are archived, not deleted.
- Games: automated playability tests (boots, completable path, frame rate), state-machine invariants, save/load round-trips.
- Robotics: simulation first; real-machine actions pass the safety envelope (11.5); low-confidence perception stops and escalates.

Generative acceptance has two tiers: hard acceptance (format, tests, invariants; fail means refuse) and soft acceptance (judge-core scores, human confirmation; score and confirmer recorded in the event stream). Soft acceptance never impersonates hard acceptance; the guarantee label travels with the artifact.

### 12.4 Side effects and permissions

Actuator cores register by side-effect tier: read-only, reversible write, irreversible write, physical action. Profiles decide which tiers are installed; task budgets decide how much can be spent. Irreversible writes and physical actions require explicit authorization by default; the authorized scope is written into the task registration, and anything beyond it is refused.

The event stream extends: task events, artifact events, authorization events, and acceptance events share the stream with call events, seq monotonic. Coreness on long tasks is computed per subtask; generative subtasks form their own tier and never mix into the exact tier.

### 12.5 Robotics and real time (optional extension interface)

Robotics is not a required part of CoreShell. This section is an optional extension: core protocol conformance does not require implementing it, but the interface hooks are reserved so it can grow. Registration reserves four optional slots that ordinary cores leave empty and are unaffected by: stream (streaming state channel), action (continuous action schema), deadline (perception-to-action latency declaration), and envelope (safety envelope parameters). Only deployments that fill these slots and claim the robotics profile must implement this section and obey the three rules below; the detailed field specs live inside that profile, not in the core protocol. Deployments without robot cores skip this section entirely.

Robotics adds three hard rules. Safety envelope: hard limits on force, speed, and range of motion are implemented inside the actuator core; the scheduling model has no authority to widen them; triggering the envelope stops the machine and records an event. Real-time cores declare deadlines: the latency bound from perception to action is registered in the interface; timeouts count as failure and stale commands are never resent. Simulation before hardware: the same task graph must pass acceptance on simulation cores before switching to a real-machine profile; the switch records an authorization event.

### 12.6 What does not change

Provenance classes, guarantee tiers, out-of-domain refusal, abstain-on-miss, no silent fallback, credit labels, event-stream audit — extension domains inherit all of it. Generative cores never promise perfection however strong; envelopes never widen however smooth the robot. CoreShell expands task shapes and verification shapes, not its guarantee language.

## 13. More domains

Every domain enters by the same questions: what part can be made exact as a core, what verifies it, and where the red lines are. Whatever cannot state its verification method is not wired in; it is registered as out-of-domain.

- Data and research: cleaning, statistics, and plotting data go to code cores; conclusion numbers must be recomputable from raw data, with data hashes in the event stream. Exploratory analysis is the scheduling model's work; landing numbers belongs to cores. Red line: estimates are never labeled as measurements; missing data states its source.
- Office and documents: format conversion, spreadsheet formulas, and citation checks go to exact cores; drafting is generative, accepted by judge cores plus human confirmation. Red line: sending externally is an irreversible write, executed only after authorization.
- Finance: bookkeeping, reconciliation, and fee computation go to code cores; money is integer cents, never floats. Placing trades is an irreversible write with physical-grade consequences: human authorization by default, limits inside the actuator core, over-limit refused. Prediction is always approximate tier; returns are never promised.
- Medicine and health: dosage computation, unit conversion, and scale scoring go to code cores; diagnostic advice is perception plus generation, reporting confidence and grounds only, never a definitive diagnosis. Red line: medication and emergency output must carry a human-review mark; low confidence goes straight to a human.
- Education: problem generation, grading, and step verification go to cores; answers are program-verified before a problem is issued. Explanation is generative, accepted by answer consistency. Red line: no problem ships with an unverified conclusion.
- Law and compliance: statute citations go through quote cores as verbatim slices; deadline computation goes to date cores. Opinion generation is soft acceptance, labeled as not formal legal advice. Red line: citing a nonexistent provision is fabrication; quote cores abstain on a miss.
- E-commerce operations: product scoring and profit estimation go to code cores, with estimated items labeled by estimation basis and data source. Listing and price changes are irreversible writes needing authorization. Red line: unavailable data is labeled as needing a third party; estimates are never dressed as facts.
- Smart home and IoT: state reading is perception; switching and adjustment are actuation, tiered as physical action. Red line: locks, gas, and heating devices default to the highest authorization tier; unknown offline state means refuse, never guess the state.
- Drones and autonomous driving: perception, planning, and control cores are separate layers; safety envelope and real-time deadlines follow the robotics clauses; simulation plus closed-course verification precede open environments. Red line: the scheduling model cannot change envelope parameters; low-confidence perception degrades to stop or hover, never drives on impaired.
- Cybersecurity: scanning and log analysis go to code cores, conclusions carry evidence citations. Penetration actions are actuator cores; the authorized scope is written into the task and anything beyond it is refused. Red line: no scanning or attacking unauthorized targets; the event stream keeps the full record.
- Translation and localization: glossaries are enforced by lookup cores; numbers, dates, and units convert through code cores. Translation generation is generative, accepted by back-translation consistency and glossary hit rate. Red line: proper names and numbers never improvise.
- Music and audio: tempo, pitch, and loudness measurement go to code cores; generation is generative, accepted by format specs (duration, sample rate, loudness) and judge scoring. Red line: copyrighted material registers its source; unknown-source material does not enter the library.
- 3D and architecture: geometry computation, collision detection, and quantity takeoff go to code cores; rendering is generative, accepted by dimension labels and structural invariants. Red line: load-bearing and safety numbers come only from code cores and carry a human-review mark.
- Agriculture and industrial control: sensor readings are perception; irrigation and line actions are actuation, envelope and authorization as in robotics. Red line: bulk physical actions run small-scope trial acceptance first, then scale.

Domain expansion does not change the protocol skeleton: a new domain first registers each core's provenance, role, domain, verification, and side-effect tier; all five present before wiring. Whatever cannot state its verification stays with the scheduling model, labeled un-cored, coreness honestly low, never padded.

## 14. Further domains and cross-cutting clauses (still 0.1)

The version does not move; domains keep expanding by the same questions: what can be made exact, what verifies it, where the red lines are.

- Customer service and sales: order, inventory, and price queries go to lookup cores; reply generation is generative, accepted by factual-citation checks. Red line: commitment replies (refunds, timelines) need core data behind them; no data, no commitment.
- Human resources: attendance, payroll, and leave computation go to code cores; resume screening is perception plus judging, reporting match grounds only. Red line: hiring and firing decisions are never made by a core alone; human confirmation is recorded as an event.
- Supply chain and logistics: route planning, inventory levels, and freight computation go to code cores; demand forecasting is approximate tier, reported as intervals. Red line: automatic replenishment orders carry limits; over-limit needs authorization.
- Energy and power: load computation and metering settlement go to code cores; dispatch actions are actuator cores under a safety envelope. Red line: grid-level actions pass both simulation verification and human authorization.
- Weather and environment: observation processing goes to code cores; forecasts are approximate tier, reported as probabilities with confidence intervals. Red line: disaster-warning wording follows registered templates; alert levels never improvise.
- Spaceflight and research instruments: orbit and attitude computation go to code or compiled cores; telemetry perception carries deadlines; command uplink is the highest authorization tier of actuator. Red line: commands pass full ground-simulation replay verification before uplink.
- Biomedical research: sequence alignment, dose gradients, and statistical tests go to code cores; candidate generation is generative, accepted by experimental data fed back. Red line: design requests involving pathogens and toxins are refused under safety review; being cored grants no pass.
- Materials and chemistry: ratios, molar computation, and property lookup go to exact cores; synthesis-route generation is soft acceptance. Red line: hazardous synthesis steps go through safety review.
- Chips and hardware design: timing analysis, power estimation, and rule checks go to code cores; layout generation is accepted by DRC/LVS hard checks. Red line: tape-out is an irreversible write; the sign-off checklist must fully pass, plus human authorization.
- Telecom and network operations: configuration generation is accepted by syntax and policy checks; change execution is tier-authorized, verified in shadow mode first. Red line: core-network changes outside the change window are refused.
- Media and news: fact-checking goes through quote cores; chart numbers are recomputed from source data; draft generation is soft acceptance. Red line: quotes are verified verbatim; no source, no publication.
- Advertising and marketing: campaign statistics go to code cores; copy generation is accepted by judge cores and compliance word-list lookup. Red line: efficacy claims need registered grounds; without grounds, generating the claim is refused.
- Sports and fitness: results, rankings, and training-load computation go to code cores; motion recognition is perception reporting confidence. Red line: injury advice defers to the medicine clauses; no diagnosis.
- Travel and transport: routes, timetables, and fares go to lookup and code cores; booking is an irreversible write under authorization. Red line: live status that cannot be found is said to be not found; historical data never impersonates live data.
- Real estate and insurance: area, tax, and premium computation go to code cores; valuation is approximate tier, reported as intervals with grounds. Red line: contract clauses are quoted verbatim; underwriting decisions get human confirmation.
- Government and public services: eligibility conditions are checked item by item by lookup cores; document checklists are accepted by rule-coverage checks. Red line: approval decisions are not made by cores; cores output check results only.
- Accessibility: sign-language recognition and speech transcription are perception cores reporting confidence; subtitle generation is accepted by transcription consistency. Red line: low-confidence segments are marked uncertain; content is never invented to fill them.

Cross-cutting clauses, all domains:

- Data tiers: core registration declares the data tier it touches (public, internal, personal, sensitive); profiles decide which tiers may be installed; the event stream records hashes and tiers, never sensitive raw content.
- Privacy minimization: perception cores output only the structured state the task needs; raw audio/video is not persisted by default; persistence requires a registered reason and retention period.
- Offline and edge: cores declare where they run (local, edge, cloud) and their resource ceilings; when offline, cloud cores are plainly unavailable, never silently degraded to approximate cores.
- Cost budget: task budgets include a cost ceiling; generative core calls record unit price and usage; over budget stops and escalates, never runs on credit.
- Multi-core conflict: when two cores disagree, no voting to paper over it; the higher guarantee tier wins and the conflict is recorded as an event; same-tier conflicts escalate to the scheduling model or a human.
- Versioning and rollback: core upgrades keep the old registration; tasks may pin versions; if a new version's verifier interception rate spikes abnormally, it rolls back automatically with an alert.

## 15. Boundaries with harness, skill and MCP

CoreShell does not replace the harness, skills or MCP. It is the exact-execution layer underneath them, supplying the guarantee semantics none of the three has: in-domain exactness, a verifier gate, refusal instead of guessing, provenance and trust accounting, and coreness.

- **Harness** (Claude Code, Codex, dsh and the like) is the host runtime: sessions, files, browser, permission UI, context management, exploration and ambiguity judgement. CoreShell mounts into it through the adapter layer of section 9. The harness decides what to explore; cores decide nothing about exploration, and the harness model does not decide whether a core result is trustworthy — the verifier gate does.
- **Skill** is procedural knowledge for the scheduling model: how a class of work should be done, written as prose and interpreted afresh each run, with no verification. Skills split in two. Open-ended know-how stays prose. The part that can be made exact compiles into a task-graph template plus acceptance specs (section 12.2): the scheduler dispatches by the graph, nodes pass acceptance gates, and coreness is measurable. A prose skill is advice; a task-graph template is a contract.
- **MCP** is a tool-connection protocol: it standardises tool declarations and call transport, and trusts whatever a tool returns. CoreShell inter-operates in both directions. Outbound, the core library is exposed as an MCP server — registry-generated declarations, with the verifier gate, refusal semantics and event log travelling with every call — so any MCP client gains exact execution without adopting the whole shell. Inbound, external MCP tools are registered as tool-layer cores with a declared side-effect level (section 12.2), and their returns pass a verification wrapper before entering a task graph instead of being trusted bare.

The division of labour in one line: the harness hosts, the skill instructs, MCP connects, and cores execute exactly and prove it.

## 16. Native protocol (coreshell/1)

CoreShell has its own wire protocol; MCP is a compatibility skin over the same semantics, not the semantics itself (section 15). Closed deployments where both ends are ours speak the native protocol end to end; open ecosystems connect through the MCP binding. This section is the wire-format and semantics specification: implement to it and you interoperate with the reference implementation. Implementation code does not go into the protocol; see 16.8. The envelope is transport-agnostic: 16.1–16.6 are transport-independent, 16.7 covers bindings.

### 16.1 Envelope

A request envelope is a JSON object:

| Field | Type | Required | Semantics |
|---|---|---|---|
| `v` | integer | yes | Protocol major version; only `1` is accepted |
| `id` | any JSON value | no | Client-chosen, echoed verbatim in the response; `null` if absent |
| `type` | string | yes | Message type, full table in 16.2; unknown types are refused |
| `payload` | object | no | Message body; absent means empty object; non-object is refused |

A response envelope is a JSON object:

| Field | Type | Semantics |
|---|---|---|
| `v` | integer | Always `1` |
| `id` | any | Echoes the request `id`; `null` when the request was too malformed to read one |
| `ok` | boolean | `true` on success, `false` for every refusal and error |
| `result` | any | Result body on success; on core refusal, the full core result is attached (16.4) |
| `error` | object | Only when `ok=false`: `{"kind": <error kind>, "message": <human-readable note>}` |
| `meta` | object | Envelope-level copy of the guarantee fields, below |

`meta` promotes these fields from the result body (promoted when present, never fabricated when absent): `source` (credit: code/lookup/compiled/distilled/carved/genome/lifecycle/tool layer), `provenance` (the seven provenance classes), `verified` (`true` passed the verifier gate, `false` failed it, `null` approximate core, no promise), `domain_zone` (in-domain/edge/out-of-domain label), `route` (the path actually taken), `credit` (credit label text), `core_id`. Guarantee fields sit at envelope level so a client cannot drop them by reading only the result body. `core_version`, `pinned`, `pinned_version`, `safety_override` and `version_snapshot` live in the result body and event log (16.5), not in `meta`.

### 16.2 Message types

| type | payload | result |
|---|---|---|
| `hello` | empty | `{protocol:"coreshell/1", types:[...], caller, profile, tools:<declaration count>, guarantee_fields:[...], refusal_is_error:true}` — version negotiation, capabilities, launch identity |
| `describe` | empty | `{tools:[...]}`, registry-generated tool declarations filtered by launch profile |
| `call` | one core call: `op` required, remaining fields are that core's inputs; optional `core` selects the core class (e.g. `genome` for research comparison) | Core result with source/verified/route guarantee fields |
| `program` | code-mode program: `steps` is a list of 1–32 calls, later steps may reference earlier results; profile/permissions propagate only from program level down, appearing inside a step refuses the whole program | `{ok, steps:[per-step results], version_snapshot}`, fail-fast by default |
| `task_graph` | task-graph spec: `nodes` (kind core/model/tool, `depends_on` ordering, `accept` gates, explicit `fallback`), optional `budget{max_cost, deadline_s}`; cycles refused | Artifacts, coreness split three ways (core/model/tool nodes counted separately), `version_snapshot` |
| `core_propose` | `{manifest}`: op/domain/interface/verifier cases/provenance/side_effect/role/domain_dose plus implementation (section 9) | Proposal id; operator/owner may propose, viewer/external refused |
| `core_verify` | `{proposal_id}` | Structured verification report: per-check results and overall pass |
| `core_register` | `{proposal_id}` | Registered op and new version; nothing registers unless verify fully passed |
| `core_deprecate` | `{op}` | Deprecation confirmation; owner only, disables without erasing |
| `core_rollback` | `{op, version}` | Rollback confirmation; owner only |
| `core_list_versions` | `{op}` optional, absent lists all | Version list and current version |

Owner approval for `core_register` is the launch identity itself: only a launch caller of owner counts as approval (required for irreversible_write/physical); a self-reported `approve` in the payload is not honoured. Lifecycle messages are exposed only on the native protocol and CLI, never on the MCP surface (section 9).

### 16.3 Identity

Identity comes from the connection, never from the message. Caller and profile are fixed at launch (reference bindings take `--caller`/`--profile`; caller defaults to `external`). A payload carrying a `caller`/`profile` different from the launch identity, or carrying `grants`, is refused at the protocol layer with `protocol_privilege`; matching values still defer to the launch identity and grant nothing. For `call`/`program` the shell injects the launch caller/profile before the task enters the hub. Caller/profile/grants in an HTTP/WS query string get the same refusal — no second identity channel for messages.

### 16.4 Error kinds and refusal semantics

Refusal is a first-class response, never an empty success: `ok=false`, `error.kind` machine-decidable, `error.message` human-readable, and on core refusal `result` carries the full core result. Protocol-layer errors never kill the connection; the next request is handled normally.

| kind | Trigger | result attached |
|---|---|---|
| `protocol_version` | `v` is not 1 | no |
| `protocol_bad_request` | Request not a JSON object, unknown type, non-object payload, JSON parse failure | no |
| `protocol_privilege` | Self-reported identity or grants in payload/query (16.3), missing or wrong token (16.7) | no |
| `protocol_internal` | Unexpected shell exception; message carries the exception type | no |
| `domain_reject` | Out-of-domain input, not found, abstention: the core says it will not answer | yes |
| `unknown_op` | op not registered | yes |
| `core_deprecated` | Calling a deprecated core | yes |
| `verify_gate` | Result stopped by the verifier gate | yes |
| `core_crash` | Core execution crashed (sandbox timeout/exception etc.) | yes |
| `lifecycle_not_found` | Lifecycle target op/version does not exist | yes |
| `core_refusal` | Fallback for core refusals not covered above | yes |

Core-layer kinds are an open set: a new core may pass through its own `error_kind`, and clients must treat unknown kinds as refusals, never as success. Profile admission and permission-ceiling refusals use the same `ok=false` plus kind/message shape; there is no side channel.

### 16.5 Version pinning and safety_epoch

Version switches happen at task boundaries, not mid-task. At the start of a `program` or `task_graph` the shell snapshots the versions of the cores involved (`version_snapshot`: lifecycle cores record version/enabled/safety_epoch, static cores record registry version/enabled) and the whole task pins that snapshot: a mid-task `core_register` does not affect the running task, new tasks get the new version; a single `call` resolves the current version. Node/step results and the event log carry the actual `core_version`, `pinned` and `pinned_version`; checkpoints carry the snapshot and resume without switching. Snapshots are minted by the shell only — a payload carrying its own `version_snapshot`/pin is refused, so old-version calls cannot be forged.

Safety exception: `core_deprecate` and `core_rollback` are the owner's stop-loss actions; they take effect immediately and increment that core's `safety_epoch` (register does not). A pinned task that sees an epoch change follows current state: deprecation refuses explicitly (`core_deprecated`) and pinning never bypasses it; rollback runs the rolled-back version and marks `safety_override:true`. Rationale: registration is capability evolution, consistency first; deprecation and rollback are stop-loss, safety first.

### 16.6 Conformance

The same request through the native protocol, the MCP binding and the in-process hub must agree on result, source and refusal kind (event-count fields such as the trust posterior excepted); contract tests run across all three surfaces. An implementer must at least pass: hello negotiation and capability fields; call success and out-of-domain refusal; unknown-op refusal; program chaining and in-step privilege refusal; self-reported identity refusal; version mismatch and malformed requests without dropping the connection; lifecycle permission gates (viewer propose refused, no registration without full verify pass, non-owner deprecate refused); pinning unaffected by mid-task registration with deprecation effective immediately.

### 16.7 Transport bindings

- **stdio JSON Lines** (reference binding): one request envelope per line, one response envelope per line, blank lines skipped; JSON parse failure returns a `protocol_bad_request` envelope without dropping the connection.
- **HTTP**: `POST /coreshell` (`/` synonymous), body is one request envelope, response is one response envelope. Status codes mark transport only; the body is always the envelope: ok 200, `protocol_*` errors 400, core refusal 422, wrong token 401, unknown path 404, wrong method 405, non-JSON Content-Type 415, body over 1,000,000 bytes 413. `GET /health` returns protocol name, launch identity and binding list.
- **WebSocket**: `GET /ws` upgrade (RFC 6455); one text message is one request envelope, answered with one text response envelope; ping gets pong, close gets close, fragmented messages are reassembled; binary frames and malformed JSON get a `protocol_bad_request` envelope without dropping the connection, oversized messages close with 1009.
- **Binding and auth**: loopback by default (127.0.0.1); binding a non-loopback address requires a token (launch argument or environment variable) or startup is refused. The token travels as `Authorization: Bearer <token>` or the `X-Coreshell-Token` header, same rule for HTTP and the WS handshake. TLS is not in the binding; put a reverse proxy in front for encryption and never claim encryption that is not there.

Binding status, honestly: stdio and HTTP/WS both landed and pass contract checks (check_http_ws_binding 27/27, including equivalence with in-process handle, WS fragmentation/ping/close, binary and malformed frames without dropping); no real browser or third-party WebSocket client has connected yet.

### 16.8 Reference implementation

The reference implementation is open source in this repository under `src/` (framework code plus the evolved-genome and distilled weights of the registered cores; event logs and the research ledger stay private): native protocol `src/cores/native_protocol.py` (envelope handling and stdio binding), HTTP/WS binding `src/cores/http_ws_binding.py` (standard library only), lifecycle `src/cores/lifecycle.py`, task graph `src/cores/task_graph.py`, code mode `src/cores/code_mode.py`. Contract checks: `src/cores/check_native_protocol.py`, `src/cores/check_http_ws_binding.py`, `src/cores/check_three_surface.py` (three-surface equivalence), `src/cores/check_version_pin.py` (pinning). This section was reconciled line by line against the implementation on 2026-12-26; anything specified here but not implemented would be marked draft-unimplemented, never written as existing.
