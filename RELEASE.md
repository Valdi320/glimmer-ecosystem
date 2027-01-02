# Portable edition scope — 0.1.0rc112

This is a clean source candidate derived from the existing installed Glimmer ecosystem. It is not a full export of the private machine.

| Component | Available in this release | Original module |
|---|---|---|
| Adaptive effort and context routing | CLI route and Python library | router |
| Request restriction classifiers | Library; CLI exposes no-tool/no-web flags | router |
| Plan schema, refutation, revision, repetition detection | CLI plan with an explicitly configured local server; design only | planner excerpts |
| Text normalization and per-question pure analysis cache | Python library; no persistent session data | session text excerpts |
| Tool-name grouping/selection | Python library; no tool dispatch or private registry | skills router |
| Local model validation and bounded JSON/tool argument validation | Python library and local API adapter | model profiles excerpt |
| Directory descriptor anchored file primitives | Python library; explicit caller-authorized paths | secure files |
| Finite constraint formalization and witness/consistency checks | CLI check and Python library | logic verify |
| Exact bounded Rust solver | Standalone build, no external crates | constraints |

The new CLI and tests are written for this port. In the source inventory, the selected installed source modules matched the corresponding source of the installed release byte for byte before portability edits. SOURCE-PROVENANCE.json lists source fingerprints and adaptations (without personal paths or repository history).

## Withheld intentionally

Model weights and binaries, private launcher and machine resource controls, personal catalogs, Graphify and session stores/history, action handlers for local projects, environment-specific or secret-bearing configuration, scripts that mutate live systems, other projects and third-party bundled data/tools. No Goose, Loop, third-party model files or vendored dependencies. Future additions require portability, provenance and safety review instead of copying a live installation.

## Validation

The documented commands exercise the extracted Python self-tests, synthetic negative/security tests, a loopback mock for plan refutation, the Rust solver's own tests, and an independent explicit finite-model CLI example. They require no real model or internet. The tests verify this portable interface, not the entire private ecosystem and not real-model performance or accuracy.

Verified candidate results: 12 Python unittest cases passed (including the original routing and logical-verification self-tests), 11 Rust tests passed, the explicit constraint CLI returned 6, and the CLI help/version/route commands passed. The loopback mock specifically rejected redirects and unexpected tool requests. Source-only release; no test binaries or logs are included.

## Session storage in this release
See SESSIONS.md. Adds a local empty store, explicit append/recovery and legacy import. The portable core and solver are unchanged; 26 Python tests passed, including 14 new session tests.

## Local lexical memory in this release
See MEMORY.md. The RC2 data format and existing commands remain unchanged. Adds explicit bounded lexical search, verifiable source references and conservative privacy filters; 43 Python tests passed, including 17 new memory tests.

## Durable local goals in this release
See GOALS.md. RC3 memory and session data formats remain unchanged. Adds explicit durable goal and FIFO queue transitions, independent idempotency receipts and recovery tests. 59 Python tests passed, including 16 new goal tests. Not an autonomous worker.

## Local model launch and conversation in this release
See RUNTIME.md and CHAT.md. The optional explicit llama-server companion uses the original resource thresholds; the conversation command connects the local-only client to the private session store. No model or engine is shipped. A real compatible CUDA 32K DFlash2 launch, generation and three-step plan with two stable reviews completed, and the owned server closed. Unsupported hardware/builds are not certified; the test with a 1536-token output cap failed closed and preserved the last valid candidate. Ordinary chat uses explicit local session selection; no automatic tools or memory discovery. In a separate real DFlash2 run two chat processes preserved four turns, returned the exact fictional code and time, and located the original source with the session bytes unchanged. The integrated Python suite passed 77 tests; the Rust solver is unchanged (11 tests verified).

## Explicit project capabilities
See CAPABILITIES.md. A private empty registry supports scoped list, read and literal search with bounded outputs, verified directory identity and hashed observations. No model dispatch or writes. Secret filtering is conservative, not a guarantee of detecting all private data.

Independent integrated verification: 93 Python tests passed in an isolated Linux environment without network or real HOME. The unchanged Rust constraint solver passed its existing 11 tests in earlier releases.

## Offline source QA
See QA.md. Explicit single-file validation, compilation and bounded test cases. The Linux namespace/cgroup laboratory refuses execution when isolation is unavailable. Python and Rust metadata compilation tested; C/C++ and Rust linked execution not certified.

Independent integrated verification: 105 Python tests passed with real namespace/cgroup tests enabled, including the selected Rust toolchain. No remaining QA scopes. The separate Rust constraint solver remains unchanged (11 tests verified earlier).

## Local tool conversation
See TOOL-CHAT.md. Explicit grant, per-request operations and local disclosure confirmation, bounded one-at-a-time calls, verified observation receipts and no implicit storage.

Independent integrated verification: 122/122 Python tests including real sandbox QA. In a separate actual local DFlash2 conversation the host executed exactly one authorized read, returned the exact fictional code and time, retained a verified observation receipt, rejected access after revocation, removed its temporary key and closed the endpoint. No broader tool calling compatibility is claimed.

## Language guides
See LANGUAGES.md. 27 original adapted guides and companion tool references, distinct historical labels, source provenance, explicit digest-pinned private registry and no automatic execution. Confirm model capability with real tasks; do not infer mastery from guide availability.

Independent integrated verification: 134/134 Python tests including real sandbox QA. Catalog: 27 guides, 10 based on installed guides, 13 experimental and 4 reference-only. The Blood recipe correction was separately tested on a finite exercise. No claim that the model has mastered every language.

## Guided programming
See GUIDED-CODE.md. Local single-file generation with reviewed guide digest and explicitly authorized QA; independent user oracles remain outside model prompts. Python tests and Rust metadata checks, bounded correction count, no live project writes. Other languages draft-only.

Independent integrated verification: 152/152 Python tests (including real sandbox QA and correction cases). Real CUDA DFlash2 model, explicit enabled Python guide, four independent hidden cases: all passed on the first source proposal inside the sandbox. Model key and endpoint closed. Other languages remain draft-only or compile-only as documented.

## Offline installer
See INSTALL.md. A fixed command dispatcher and version-specific verified source installer. Explicit existing destination, independent manifest SHA-256, strict clean archive, no replacement or network. Old versions and user state retained.

Independent integrated verification: 164/164 Python tests including real sandbox QA; installer twelve cases pass. A clean archive was installed in isolated Linux with empty synthetic HOME, no network or GPU, then its version-specific launcher ran routing, listed 27 guides and initialized distinct private session/goal stores from another directory. Duplicate installation was refused. Same host under isolation, not a second physical Linux machine.

## Durable text goal step
Explicit one-step local text model worker with conservative time reservation, single state authority, life lock, atomic receipts and explicit crash recovery. Format 2 upgrade is one-way for old readers; no retry or autonomous queue start.

Independent integrated verification: 185/185 Python tests including QA and process interruption/concurrency. Real local CUDA DFlash2: one authorized text result finalized, conservative time reservation 45/180 seconds, remaining135, duplicate replay refused and byte-identical state preserved, successful pause, local key and endpoint closed. No autonomous queue or externally effective actions.

## Bounded multi-step text goals
Explicit 1–8 local text steps, exact revisions, deterministic per-run operation IDs and conservative time reservation. A used run ID cannot be replayed automatically; no external actions, automatic completion or queue transfer.

Independent integrated verification: 196/196 Python tests including real QA and durable process tests. A real compatible CUDA DFlash2 session executed two consecutive authorized text steps, correctly preserved the fictional code from the first in the second, finalized two receipts, reserved 90 of 180 seconds, and rejected replay without changing state. No external actions or automatic queue start.

## Compiled language verification
Optional explicit trusted Zig release supplies C compile/test, C++ object compile and Rust linked tests. Compilation cap defaults to 10 seconds, opt-in 20 seconds without changing CPU/memory/task caps. C++ Zig linked execution refused. Independent hidden user oracles remain unchanged.

Independent integrated verification: 210/210 tests, including actual isolated compiled language fixtures. Real compatible CUDA DFlash2 session: C four hidden cases after one invalid model proposal was corrected; linked Rust three hidden cases on first proposal. C++ Zig compile validated; linked C++ Zig refused under limits. No compiler redistribution, no reduced safety limits.

## Adaptive conversational planning
Original pure intelligent-action router with session-local mode controls, depth-adjusted plan/refutation budgets and exact session append. Offline external-evidence blocker, ambiguous scope clarification, no plan execution.

Independent integrated verification: 221/221 Python tests including real QA and two literal Markdown example regressions; the exact QA.md Python sample executed and printed the expected newline-terminated output. A real compatible CUDA DFlash2 conversation used direct text, brief and deep plans, one shared session and explicit external-evidence refusal/mode switches. First explicit high-reasoning run hit time limits and preserved valid incomplete designs. After adjusting brief effort and using the normal profile, both brief (5 steps) and deep (7 steps) reached stable design in four calls each; this is limited observed behavior, not proof of correct implementation. No plan execution. Bilingual README consolidated; independent RC14 Debian install evidence retained.

## Explicit contextual memory
Scoped session selection, previewed source excerpts and approval bound to exact current evidence, destination and store revision. No full-history disclosure, hidden search, model-written memory or automatic persistence.

Independent integrated verification: 236/236 Python tests. Real DFlash2 contextual memory selected only one authorized fictional session, correctly recovered its code/color and reference, excluded a conflicting unauthorized session, left store bytes unchanged and rejected stale approval after a deliberate append. No full history sent or persistence.

## Guarded project file changes
Independent operator preview and approval for one existing text file replacement or one absent filename. Full bounded diff, exact source and target identity, atomic replacement/no-replace create, explicit reversal only, no automatic model writes.

Independent integrated verification: 270/270 Python tests, including actual isolated QA and guarded filesystem tests. Separate real CLI run created one synthetic file, refused duplicate creation, replaced reviewed bytes, then explicitly reversed the replacement to exact original bytes; mode 0600 preserved. No real user project or model write authority.

## Guided result save
Exact complete guided-code JSON and candidate hash validation, independent preview/approval for guarded create or replace, only source bytes written. Reported QA status is not independently authenticated or verified by save.

Independent integrated verification: 286/286 Python tests. Separate end-to-end run used the previously verified real Glimmer C result, rejected an altered JSON approval, saved exact source to a fictional project, then separately recompiled and reexecuted the saved source against the original four independent cases, all passed. Save itself verifies content/approval, not QA authenticity.

RC19 adds a bounded read-only doctor with explicit optional resource and loopback checks. It does not certify tool or sandbox compatibility.

RC20 adds bounded offline multi-file Rust library QA using explicit sources only; arbitrary project, dependencies and independent test attestation remain outside scope.

RC21 adds bounded explicit multi-file previews and batch approval; independently verified per-file application and honest partial failure. No automatic replay, rollback, external writes or atomic multi-file guarantee.

RC22 adds read-only selected goal/run inspection and recovery guidance without inferring original planned steps, model calls or state mutation.

RC23 adds explicit-source C/C++ Clangd hover/definition via bounded read-only offline LSP. Results are not diagnostic certification.

RC24 adds explicit-source Node and native TypeScript strict QA. No package installation, arbitrary projects, or host fallback.

RC25 connects JS/native TS to the guide-backed generation and independent user-oracle workflow with guarded save; explicit toolchain and approval required.

RC26 adds a bounded explicit project source map: hashes, Python AST observations and syntactic import candidates, no inferred runtime relationships.

RC27 adds bounded explicit public HTTPS evidence retrieval without redirects or authorized instructions from the content, and documents the tested native TypeScript recipe.

RC28 adds selected-source local research synthesis with exact citation checks, deduplication and partial-source receipts. No autonomous search or semantic truth guarantee.

RC29 adds explicit optional local SearXNG search candidate retrieval, no automatic page fetching or external provider certification.

RC30 adds explicit-source offline Go QA, preserving the existing sandbox with a measured compile-only 16 MiB intermediate file allowance and 8 MiB final artifact cap.

RC31 adds Go to guide-backed generation and independent QA/save; real DFlash2 generation checked with four independent cases.

RC32 adds a fresh private no-clobber workspace initializer and explicit existing-assistant chat shortcut.

RC33 adds private reviewed dialogue transfer with digest-checked new session and duplicate-safe matching import.

RC34 adds read-scoped local model replacement proposals with verified source digest and separate bundle preview/approval.

Selected-source planning: preserves source failure receipts, shares model budget, validates step references without certifying semantic truth, and never executes the plan. See [EVIDENCE-PLAN.md](EVIDENCE-PLAN.md).

RC36 adds optional Graphify queries on explicit graph snapshots, with fixed commands, sandbox preflight, trusted read-only dependencies and no graph generation or production edits. See [GRAPHIFY.md](GRAPHIFY.md).

RC37 adds explicit language, date and page filters to the existing loopback search adapter, plus visible candidate and failure counts. It does not certify locale/date coverage or install a provider.

RC38 adds bounded Graphify code-only artifact generation from selected source snapshots, using the existing sandbox, exact source hash checks and separate guarded save. Python cross-file call tested; upstream Rust test missed a real cross-module call, so semantic completeness remains unverified.

RC39 adds Rust Analyzer hover and definition for explicit dependency-free crate snapshots. Real cross-module definition recovered a relationship Graphify omitted, and the unknown-symbol control returned no definition. Existing sandbox caps retained with bounded CPU affinity.

RC40 adds an explicit project-granted Rust Analyzer query wrapper with before/after source and grant checks and the same scope and budgets.

RC41 optionally advertises project Rust Analyzer queries to the explicit local tool-chat on request, preserving the existing grant, tool budget, source checks and observation receipts.

RC42 permits explicitly approved Graphify existing-graph queries in tool-chat, with the same grant and receipt controls, and supports using Rust Analyzer in the same local conversation. No model-led graph creation or edits.

RC43 consolidates the English and Spanish quick-start documentation and the current capability inventory, with an explicit command coverage/documentation consistency test. No functional permissions or model changes.

RC44 adds optional Bob 1.4 structural inspection of explicitly selected self-contained GLB assets. Real closed and open mesh metrics verified; malformed/external-reference inputs refused. No visual or physical quality certification, no asset modifications.

RC45 adds isolated Bob-Pipe candidate generation, checked structural inspection, bounded untrusted parse diagnostics and separate digest-approved GLB export. Real Glimmer corrected its first invalid script after a verified syntax example; a five-part table passed dimensional checks and exact export.

RC46 adds the explicit Bob-Pipe guide and local-model generation with bounded retries, trusted offline Bob evaluation and independent optional geometric criteria; only a verified new candidate is created.

RC47 adds isolated Sculta geometric contact critique and an optional independent contact oracle before Bob guided generation. Real tests distinguish flush contact, gap and volumetric intersection even when Sculta's generic clean flag is true for a gap.

## Muslin garment QA

Optional separately installed Muslin 2.1.0 and Bob 1.4, bounded template simulation and structural inspection of a new GLB. No wearable or visual certification, no production replacement.

## Ferracotta creature QA

Optional separately installed Ferracotta 0.2.0 and Bob 1.4; built-in creature candidates, typed optional iris edit, dry-run/export identity and structural mesh inspection. No motion or visual certification, no production replacement.

## Guided asset parameters

Explicit Muslin/Ferracotta selection and independent parameter criteria; bounded local-model proposals, observed preset checks and Bob digest before guarded creation. No visual or motion certification.

## ProofGate console regression profile

Original eight-state Rust gate reused, independent exhaustive 65,536-state test; reviewed source/contract/selected tool binding, real positive and mutant observations and reordered input run. No whole-program, visual or formal-proof claim.

## Basic documents

Native document-format generation ported: DOCX, literal-cell XLSX, optional Cairo/Pango PDF, bounded ZIP/XML and isolated Poppler read. Explicit file creation without overwrite; no macro/formula execution, OCR or visual quality certification.

## Ephemeral semantic memory

Optional native E5 CPU worker, pinned separate ONNX/tokenizer, scoped canonical session/range, derived vectors only in memory. Bilingual retrieval verified on synthetic messages. Explicit privacy opt-outs and stale source checks; similarity is not evidence of truth.

## Approved semantic memory conversations

Optional single-session E5 retrieval in the existing memory-chat preview/approval flow; exact canonical source recheck and approved citation subset. No cross-session semantic disclosure by default, no history append, no factual certification.

## Bounded semantic vector cache and single-load retrieval

Optional private vector-only cache and exact canonical source recheck. Original E5 worker loads once per retrieval and uses a separate query batch to avoid quantization/padding inconsistency. 128-chunk synthetic source recovery, stale approval and outside-scope controls. No production installation or automatic global index.

## Custom skill registry

Explicit private guide or fixed trusted executable manifest, exact owner-reviewed binding and exact smoke result, isolated read-only CPU operation and changed-binary refusal. No automatic download, arbitrary command execution or private adoption data bundled.

## Guided custom skill selection

Local model selects one approved operation from a bounded list, or abstains.
The source is not sent to the model. Separate digest-bound preview and execution
approval; only the reviewed fixed operation and exact source can execute.

## Structural AST search

Optional pinned ast-grep runtime, explicitly authorized source snapshot, isolated
read-only execution and exact text/byte/Unicode-coordinate checks. Eight language
parsers exercised in real tests; limits and C pattern syntax documented.

## Equivalent-output code benchmark

Pinned Hyperfine 2.0, independently supplied exact output, compiled artifacts
mounted read-only, two pre-timing checks per variant and post-timing recheck.
ABBA blocks, six samples each, conservative observed verdict or inconclusive.
Actual C and Rust fixtures; incorrect output prevents timing.

## Local image handoff and structural receipt

Explicit bounded request, native FLUX/Z-Image selection and exact planned
lettering, seeded size/count, owner-reviewed reference/output identity,
full PNG decode and empty/damaged/unchanged/duplicate controls. Does not launch
the external image engine or certify visual/lettering quality. Direct link to
the independently installed RC55 preview.

## Direct local image engine

Separate optional SD CLI adapter for one candidate, pinned complete engine tree
and weight digests, cooperative GPU lock/resource monitoring, fixed isolated
GPU argv, full PNG verification and no-overwrite publication. Does not
redistribute dependencies or certify visual/lettering quality. Real 512x512
FLUX and Z-Image outputs, plus an edited synthetic reference, all verified. Direct link to
independently installed RC60 preview.

## Atomic image batches

Native batch count of one to four, all generated PNGs verified for complete
decode, count and distinct content before exclusive publication of an entire
new private directory. No replacement of an existing destination, including
a concurrent creation. No partial success. Editing remains single-image.

## Local model image interpretation

Natural-language request to reviewed exact image schema; explicit local
disclosure, locked fields, exact literal visible text from the request,
reference digest not disclosed, clarification/no action when missing.
Actual DFlash examples verified; no generation without separate owner approval.

## Adopted skill project templates and pinned bundles

Explicit project input path and fixed bounded read-only template files, full
pinned runtime bundle mounted separately where a tool needs adjacent libraries.
Actual Blood 0.0.28 offline check and test verification, incorrect test refused.
No generic postprocessor or automatic installation.

## Isolated compiled artifact execution

Adopted project skills may compile a fixed ELF artifact and execute it directly
in a separate read-only sandbox. Structured pinned paths, separate build and
execution diagnostics, source/artifact identity checks, no generic interpreter.
Actual Rust-dialect and native Rattle examples, incorrect mutant refused;
explicit experimental unproved build, not a formal proof.

## RC66 — Gleam JavaScript verification

Adds a fixed offline compiler + Node harness for dependency-free Gleam. Pinned compiler and Node binaries, exact input retention, bounded regular generated module copies and a separate read-only execution sandbox. Gleam 1.19.2 and Node 20.20.2 passed a correct example, rejected a wrong result, and rejected invalid source. The tool is an explicit QA command, not a generic postprocessor.

## RC67 — first-run offline demonstration

Two fixed JSON requests use the same program and mutant, adding just one
independent zero case. Real Bazzite verification with the RC66 proof gate:
weak contract rejected (exit 3, zero mutant mismatches), expanded contract
admitted (exit 0, one mutant mismatch). No model, GPU or code changes to the
gate. Both READMEs link the demo. Independent Debian cloud sandbox execution
was not available; the previous clean installation test is separate.

## RC68 — fixed scripted headless ELF checks

An approved text template may be passed to a compiled ELF via its fixed
`--run` operation, preserving the separate read-only execution sandbox and
complete exact smoke checks. Real FangEngine/Rattlib quiet (120 frames) and
movement (156 frames) smoke outputs matched; the double-collection mutant
failed an invariant, score 41 instead of 1, exit 1. The Rattle build was
explicitly unproved. No generic post scripts, graphics engine or external
binary redistribution.

## RC69 — native Odin verification

Pinned dedicated Odin and minimal Clang toolchain trees, fixed compilation
in the existing writable temporary sandbox, then a verified ELF in a
separate read-only sandbox. Correct result 42, incorrect result and invalid
source distinguished on the actual local nightly. No package fetching or
fallback to host execution. No external binaries bundled.

## RC70 — ready-to-review tool recipes

Six separately installed tools, nine fixed operations, complete exact smoke
outputs and independent semantic negative controls. The recipe command only
generates a manifest, never downloads/adopts/runs a tool. Existing owner
preview and adoption are unchanged. No external binaries, private paths or
project data.

## RC71 — native Zig and refreshed independent install baseline

Full explicitly pinned Zig release tree, a profile-specific bounded file
count, unchanged generic limits, and fixed safe stripped native build.
Exact isolated result 42, incorrect result and invalid source distinguished
on the real local Zig release. No external binaries bundled. The separate
RC70 clean Debian install verified 242 files, passed 646 tests and skipped
77 optional-tool tests; both README entry points now link to that tested
preview.

## RC72 — scoped hybrid semantic retrieval across sessions

Combines one local query embedding with lexical and semantic rank fusion
over one to eight independently pinned, private session indexes. Explicit
scope, byte/hit limits, source revalidation before/after, no unselected
session enumeration or language-model disclosure. Real CPU E5 bilingual
cross-session retrieval and synthetic tamper/race/append controls passed.

## RC73 — reviewed multi-session context for local answers

Adds the scoped hybrid search to the existing preview/approval workflow.
Explicit session and index scope must match, every canonical citation is
rechecked, the model receives only the reviewed excerpts and indexed-range
coverage, and answer references must belong to those excerpts. Changed
sources/indices, altered approval, mismatched role or query and unapproved
citations refused.
The real local DFlash model subsequently answered the two-session synthetic
motorcycle question with both grounded values (45 km and 120 euros) and both
permitted references while the conflicting third-session value was excluded.


## RC74 — lightweight local terminal

Interactive terminals now show a colored (optional) presentation of the existing
assistant modes, actual elapsed wall-clock time, and backend-declared completion
tokens when present and valid. Text is sanitized, a plan is explicitly labeled
as design-only, and piped or explicitly requested JSON retains the previous
machine interface. Six new tests cover real pseudo-terminal interaction with a
local mock API, JSON pipes, no-color, metrics and hostile output refusal.
No streaming, live reasoning display or new autonomous actions are added.
See TERMINAL.md.


## RC75 — optional selected-source claim review

With `research-evidence --review-claims`, each claim's literal numeric tokens
must be present in its own citations before a separate local model call checks
the subject, quantities, units, relationships, and negation. All claims must
receive a valid supported verdict with literal review quotations contained within
their original cited excerpts, and contradictions must retain two distinct
sources. Unreviewed, unsupported, or malformed claims are not returned as a
reviewed report. This checks structure and numeric inclusion, not semantic
truth. The second call sees only existing cited excerpts; no additional web
fetch or tool actions. The original one-call mode remains unchanged.
Eleven new tests exercise the opt-in workflow and controls.

Real 32K DFlash2 trial, synthetic source texts only: the initial two-pass
review correctly rejected detached quotes that omitted the entity despite the
right quantities. After allowing the first pass to require full relevant
subject-bearing clauses within the same quote limit, the real model correctly
reviewed both 45 km and 120 euros with their distinct source references.
This is one real positive trial plus the earlier useful negative controls,
not a claim of universal factual accuracy.


## RC76 — optional shared local runtime FIFO

A caller can explicitly use a common private queue directory for cooperating
runtime launches. Strictly increasing tickets, FIFO admission, atomic durable
state under a private transaction lock, bounded wait and same-boot/PID-namespace
identity prevent ordinary concurrent admissions. Dead waiting owners are pruned
only after identity checks; an active orphan stays blocked, because its child
may still run. No arbitrary command runner, automatic orphan unlock, private
scheduler or new resource permission. Existing per-runtime lock, six-sample
preflight, port checks, and monitor remain in force. 14 new tests cover real
process contention, cancellation and orphan/invalid-state controls; two actual
CPU runtime launches using an inert mock engine also obtained tickets in order
and returned the queue empty. This is not a real inference benchmark.


## RC77 — append-only private semantic-index extension

The explicit `semantic-index extend` command creates a new, hash-verified
cache for a larger end position within the same bounded session range and
role. The original file is never overwritten. The canonical old prefix,
store identity, selected model/tokenizer, source cache hash and current
revision are checked before and after extension; only the new rows and the
last incomplete old E5 batch are embedded. Complete batches are reused exactly.
Real E5 tests found that adding a row to a partial quantized batch changes
its embeddings, so recomputing that tail preserves equivalence to a fresh
index. With 80 old chunks and one added chunk, 80 were reused, one embedded;
measured extension 1.299 s vs fresh build 1.563 s in one local test. A small
partial-batch case was slower (1.256 vs 1.075 s), so these are not universal
speed gains. Vectors and retrieval matched fresh builds within the specified
test tolerance. No raw text, private histories or unselected sessions are
persisted or sent. 13 new tests, including two real E5 trials.


## RC78 — explicit PDF page selection

The isolated Poppler reader now accepts a 1-based inclusive range of up to
ten pages, within the verified page count. It separately reports whether the
selected extraction completed and whether the full document was only partially
read. Default first-ten behavior, size limits and fixed offline command
arguments remain; no OCR or web-policy change. Eight new tests, including
a real synthetic 12-page PDF. A separate public 25-page official PDF was
read with the original first-ten scope and explicit pages 24–25. The first
ten did not contain the target municipality rows, but pages 24–25 contained
both target rows; page 1 contained the year heading. No official document
bytes or extracted text are bundled. This validates document selection,
not model reasoning or legal advice.


## RC79 — selected local PDF evidence and claim review

The new `research-pdf` workflow reads only explicit hash-pinned local PDFs
and bounded selected page windows through the existing isolated Poppler
reader. The local model receives no path metadata or entire document unless
the selected windows happen to cover it. Normalized whitespace allows literal
window citations; distinct pages within one document do not count as distinct
sources in contradiction checks. Each claim receives numeric-token checks
and a second local model review of the exact selected citations. Source hashes
are checked before and after each model call. No network, tool execution,
new permission or raw document persistence; truth verification remains false.
Thirteen new unit tests cover window identity, range, quotes, audit and
changed files. The public web URL restrictions are unchanged.

Real local 32K DFlash2 trial on a hash-pinned public 25-page official PDF:
the year heading on page 1 and municipality row on pages 24–25 provided
two distinct windows of the same document. The original model output had
an incorrect limitations field type; the strict parser refused it. After
clarifying the schema prompt, the answer explicitly cited both windows and
passed review; a deliberately incorrect municipality attribution with unchanged
numeric tokens was separately rejected by the reviewer. This is a document-
specific positive and negative check, not external fact verification.

RC80 ports the native SQLite fixture laboratory as `sql-qa`: explicit in-memory setup, one read-only query, exact columns and ordered rows, bounded output and independent oracle. No real database file is opened, no attachment or extension, and no host fallback. See [SQL QA](SQL-QA.md).

RC81 adds explicitly selected, owner-private, hash-pinned closed SQLite snapshot reading. The original is never opened by SQLite; a verified immutable copy is queried in the offline sandbox, with source identity and sidecar checks before and after. WAL-mode files and complex schemas are refused. [SQL QA](SQL-QA.md).

RC82 ports standalone type-module checking and pure Roc expectation testing with explicit pinned static compiler, no platform/packages, separate caller expectations and exact nonzero test count. The real nightly was checked against valid, invalid and mutated code. [Roc QA](ROC-QA.md).

RC83 ports standalone Bend 2 and Lobster CPU verification with pinned bundles, fixed check and run phases, exact separate output oracle and no GPU or network. A fictional SQL payout/reopen example verifies distinct legitimate equal amounts and repeated-ID negative controls. [Experimental QA](EXPERIMENTAL-QA.md), [SQL QA](SQL-QA.md).

RC84 ports standalone Koka compilation through fixed one-job optimized GCC and pinned lld, followed by separate read-only isolated executable verification and exact stdout. The earlier GHC thread cap, debug intermediate size and absent system linker were handled without weakening sandbox limits. [Koka QA](KOKA-QA.md).

RC85 ports fixed offline Flix 0.82.3 checks and separately authored assertions using a dedicated pinned JDK/JAR tree and an empty dependency manifest. No generated sample tests; exact nonzero named test count, skipped and failed tests refused. [Flix QA](FLIX-QA.md).

RC86 adds fixed deterministic Proptest 1.9.0 integer property QA: independent restricted arithmetic oracle, 256 generated cases per seed, shrinking counterexamples, explicit pinned prebuilt dependency bundle and artifact-only execution. Existing sandbox caps remain unchanged. [Proptest QA](PROPTEST-QA.md).

RC87 ports Idris 2 0.8.0 standalone total type checks and separately authored natural-number equality witnesses, with a second explicit no-metavariables attestation. An incomplete hole may otherwise return zero from Idris. Pinned relocated Chez/Idris runtime, system loader, no network/host fallback. [Idris 2 QA](IDRIS2-QA.md).

RC88 adds Criterion 0.7.0 fixed function-level benchmarks: independent output checks before/after, reversed-order rounds, 10 raw samples per variant and round, recomputed mean/median and verified intervals, conservative observed-only verdict. Pinned release libraries, unchanged offline sandbox caps. [Criterion QA](CRITERION-QA.md).

RC89 ports Lean 4.37.1 standalone Nat-core proof checks with independently stated equality or general propositions, exact per-theorem axiom-dependency receipts, and a deliberately reduced pinned runtime within existing caps. No Mathlib, code generation, runtime execution or host fallback. [Lean 4 QA](LEAN4-QA.md).

RC90 ports Verus 0.2026.12.20.7c69201 with independent unconditional proof harnesses, native --no-cheating, fixed Rust/Z3 and exact nonzero successful whole-crate verification receipts. No codegen/run, assumptions, third-party binaries or host fallback. [Verus QA](VERUS-QA.md).

RC91 ports Kani 0.68.0 bounded finite-type Rust model checks using separate independently stated assertions, exact single-harness verification and named successful check receipts. Default overflow, memory, reachability and unwind checks retained; no arbitrary solver parameters or host fallback. [Kani QA](KANI-QA.md).

RC92 consolidates the eleven bounded native quality-verification adapters behind one explicit catalog/preview/run interface. Review digest binds tool, spec and runtime; each adapter retains its independent validation and observed output. No automatic discovery, generic argv, model disclosure or host fallback. [Quality verify](QUALITY-VERIFY.md).

RC93 adds a separate reviewed local-model source-drafting step for Kani, Proptest and Criterion. The caller's test oracle and benchmark baseline stay outside the model payload and unchanged in the resulting specification. The proposal is never a successful verification and cannot authorize execution; use the existing quality-verify preview/run interface. [Guided quality](QUALITY-GUIDED.md).

RC94 ports a read-only Git status inspection for one explicit dedicated repository, through the existing offline sandbox anchored to an open directory descriptor. Git configuration with filters or includes is refused; external fsmonitor is disabled. Bounded NUL porcelain output, sensitive paths omitted, no commit, remote, model disclosure or host fallback. [Project Git](PROJECT-GIT.md).

RC95 connects an explicitly granted set of existing Rust library files to the fixed offline Cargo laboratory. Preview binds source hashes, grant, mode and selected toolchain paths; run requires separate approval and rechecks the grant and source snapshot after verification. Real project manifests, dependencies, build scripts and target directories are not used. Reported tests remain self-reported, not independent proof. [Project Cargo QA](PROJECT-CARGO-QA.md).

RC96 adds an explicitly reviewed public artifact fetch by independently supplied SHA-256 and exact bounded byte count. Reuses public-DNS and pinned-IP HTTPS protections, refuses redirects/credentials/query/private addresses, publishes mode-0600 verified files atomically without overwriting. Does not extract, execute or install downloaded software. [Artifact fetch](ARTIFACT-FETCH.md). RC95's independent Debian installation and 834 applicable tests are now linked from both READMEs.

RC97 adds two practical, separately reviewed portable workflows: inert offline ZIP/tar.gz extraction with strict path/type/member/size bounds and no-overwrite publication; and selected Python module execution or exact-output tests with explicit project grants, source hashes and independent caller cases. Neither runs downloaded software automatically or invokes production projects. [Archive staging](ARCHIVE-STAGE.md), [Project Python QA](PROJECT-PYTHON-QA.md).

RC98 is a documentation and onboarding preview. It adds a measured first-five-minute trial using the verified RC96 release, links the actual recorded RC95 ProofGate demonstration and its source package (hosted on RC97), and explains how to contribute. Runtime code is unchanged from RC97 apart from the version marker. No new model capability or independent verification is claimed by this documentation change.

RC99 adds reviewed offline single-package vendored Cargo QA with a pinned local rootless Podman image, isolated source snapshot and checked container configuration. Tests report results, not independent proof; no downloads, project writes or generic host execution. [Vendored Cargo QA](VENDORED-CARGO-QA.md).

RC100 adds selected one-file Git HEAD/index/working-tree raw text review with checked blob IDs, separate staged/unstaged changes and rechecks; no index writes, model disclosure or remote actions. [Git text review](PROJECT-GIT-DIFF.md).

RC101 adds explicitly owner-written private notes, isolated general/project scopes, revision-checked create/replace/forget and reviewed local-model note-only context with checked references. Optional interactive commands retain current planning mode and do not store conversation data. [Owner notes](OWNER-NOTES.md).

RC102 adds selected-corpus local documentation search, checked source line excerpts and explicitly reviewed local-model citation context; no corpus shipped or automatic retrieval. [Local documentation](LOCAL-DOCS.md).

RC102 also adds explicit reviewed file operations (anonymous-inode no-overwrite copy, single-directory creation), with source and parent identities and exact content hashes. Move is deliberately not automated because pathname rename cannot condition its source inode atomically. [File operations](FILE-OPS.md).

RC103 adds local derived goal/attempt receipts with exact acknowledgments and no external delivery, and bounded explicit-directory recent PNG/JPEG/WebP signature selection with file hashes (not visual decoding). [Goal notices](GOAL-NOTICES.md) · [Recent images](IMAGE-LATEST.md).

RC104 fixes RC103 recent-image selection ignoring the requested result limit: it now stops reading candidates when the limit is reached, keeping the five-candidate bound. Regression tests cover limits 1–5, invalid candidates, and the CLI.

RC105 adds durable one-shot quality jobs for existing approved adapters, with exclusive cooperative lifetime lock, immutable reservations and receipts, explicit result reading, no automatic retry or arbitrary commands. The unused legacy transfer helper now refuses moves and delegates copies to the reviewed safe-copy route.

RC106 adds explicitly reviewed staged-only local Git commits in an offline namespace sandbox, with exact reviewed content and commit metadata, ordinary Git locking and prepared branch CAS. No staging, hooks, remote, signing or arbitrary shell.

RC107 adds reviewed CPU-only literal PNG label editing using the existing offline sandbox and pinned system renderer/font. Exact pixel comparison outside the selected rectangle includes transparent RGB values; a new output is published without overwrite. [Image labeling](IMAGE-LABEL.md).

RC108 refreshes the Blood guide to 0.0.30, preserves the earlier 0.0.28 project fixture and adds a separately enabled real-compiler regression for 0.0.30. Both offline adopted-skill adapters passed exact check/test and rejected the deliberately incorrect result. Guide changes require owner re-enablement; no compiler is shipped, no runtime auto-upgrade or model mastery is implied. [Blood guide](LANGUAGES.md) · [Adopted project skills](SKILLS.md).

RC109 makes text chat and bounded tool-chat respect a single monotonic HTTP deadline, including slowly arriving headers and bodies. Both local adapters share the checked loopback transport; existing response size bounds remain. A timed-out client request does not prove that the local server stopped generation.

RC110 adds five portable, explicitly registered guide-only manifests adapted from reviewed local tool reference guides: Patina, Game Assets, Outprinted CAD, Realistic Model Remaster and llama.cpp comparisons. No runtime, binary, third-party code or private configuration is shipped; each manifest explicitly requires preview and owner approval. Focused tests verify all five register only as guides, reject unconfirmed or altered requests and cannot execute. [Optional reference workflows](TOOL-GUIDES.md).

RC110 verification: independent Debian 13 Python 3.12.16 default suite ran 1,239 tests: 1,044 applicable passed and 195 optional real-tool cases skipped. The version-specific clean source installer verified all 369 files and the installed launcher registered all five guide-only manifests after explicit preview/adoption, rejecting every attempted execution. No external runtime or local model was tested for this documentation-only release.

RC111 closes a literal-date attribution defect in reviewed web and selected-PDF synthesis. In addition to existing numeric tokens, complete ISO and numeric slash dates must appear in both the claim's cited excerpts and the review's supporting subquotes. Eight original tests cover recombined dates, literal positive controls, supporting subquotes, timestamp dates, and the web and PDF paths. The older unreviewed web mode is unchanged. This check does not validate calendars, dates in words or truth.

RC111 verification: the default suite on the Linux development PC ran 1,247 tests (1,051 applicable passed, 196 optional cases skipped). A separate clean source installation verified all 370 manifest files; the installed launcher reported RC111 and all eight new focused tests passed. Independent Debian 13 Python 3.12.16 clean installation also verified all 370 manifest files; 1,052 applicable passed, 195 optional cases skipped. No real model was required for this fix.

RC112 closes a literal memory-amount omission in reviewed web/PDF synthesis: a claim of 64GB could previously pass the numeric check against 32GB because attached unit suffixes hid the numbers. Common memory amount/unit pairs and /s rates must now match in the claim excerpts and review subquotes, with spacing variants accepted and exact case, prefixes and rates retained. Twelve new synthetic tests cover wrong/recombined amounts, distinct units, rates, supporting subquotes, decimal/grouped spacing and web/PDF paths. Other units remain subject to model review; this is not a unit converter or truth verifier. Unreviewed mode remains unchanged.

RC112 candidate verification: Debian 13 Python 3.12.16 default suite ran 1,259 tests: 1,064 applicable passed and 195 optional real-tool cases skipped. No real model was used.
