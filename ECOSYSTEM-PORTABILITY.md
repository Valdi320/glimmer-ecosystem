# Capability inventory: portable edition vs. private ecosystem

The portable core is an installable toolkit, not a byte-for-byte export of the private machine. Its scope is explicit; never infer that an unlisted test or capability passed. [README](README.md) · [Español](README.es.md).

| Area | Available and verified in the portable toolkit | Not certified or not included |
|---|---|---|
| Local model and runtime | Loopback API, resource validation, explicitly configured llama-server and CUDA DFlash2 32K verified on one Bazzite GPU | Other engine/hardware combinations and full native launcher equivalence |
| Conversations and effort | Adaptive plan mode, explicit individual/constant/off, transcript stores, bounded planning, same-model reviews and lightweight colored terminal | Universal reasoning accuracy; full private terminal/GUI workflow |
| Memory and history | Durable local sessions, lexical search, explicit approved context and dialogue transfer, owner-written scoped durable notes with explicit reviewed local-model disclosure; optional CPU E5 semantic retrieval from bounded selected sessions and private vector-only cache; explicit multi-session hybrid search and bounded incremental extension | Full native global semantic index, private history and knowledge stores |
| Research | Explicit offline selected local documentation with hashed source excerpts and reviewed citation context, selected-source HTTPS evidence, quoted-source verification, optional per-claim numeric and model review, reviewed hash-pinned local PDF windows, critical planning with claim-reference audit; loopback SearXNG locale/page/time requests verified on real temporary provider | Automatic comprehensive discovery, truth/semantic verification, every-engine coverage |
| Projects | Narrow read grants, hashed observations, Python AST source map, eight-language structural search and model proposals; guarded manual single/multi-file changes, reviewed local file copy and directory creation; dedicated Git status and exact selected-file staged/unstaged text review via read-only offline sandbox; explicitly reviewed staged-only local Git commit with unchanged worktree | General autonomous write authority, atomic multi-file transactions, arbitrary project-wide build, automatic staging, general Git write authority or remote actions |
| Graphify | Explicit existing-graph queries using separate trusted installation, isolated selected-source generation, model query tool; Python call extraction tested | Static completeness; Rust test omitted real cross-module call, graph is not proof of execution |
| Rust Analyzer / Clangd | Explicit scoped hover and definition. Rust cross-module definition and unknown-symbol control verified; DFlash used Rust + Graphify in one conversation and cross-checked result | Full Cargo dependencies, build scripts/proc macros, project-wide diagnostics or runtime correctness |
| Programming QA | Explicit isolated Python including selected multi-module project source observations and exact-output tests, C, Rust, C++ compile checks, dependency-free Cargo library including explicitly granted selected project source snapshots, reviewed vendored single-package offline Cargo in rootless Podman, JS/TS, Go, fixed Gleam JS, standalone pure Roc, CPU Bend2/Lobster, standalone Koka/Flix, fixed Proptest integer-property QA and Criterion function-level benchmarks, standalone total Idris 2 equality checks and Lean 4 Nat-core theorem checks and Verus unconditional proof QA and Kani bounded model checks, unified reviewed quality-verify dispatcher for all eleven bounded tools plus separately reviewed model drafting for Kani, Proptest and Criterion with unchanged hidden caller oracle and in-memory SQLite fixtures and explicit closed hash-pinned rollback-mode snapshots with exact result oracles; separately approved guided generation and save | Live or WAL database access, arbitrary dependency graphs or untested compiler platforms; the ProofGate console regression profile is scoped evidence, not formal proof of all code; no execution outside the sandbox |
| Languages and guides | 28 original adapted language guides, five optional guide-only tool manifests and explicit private custom skill manifests; verified Rust, Python, C, JS/TS, Go, Gleam JS, Blood and Rattle workflows; exact smoke-gated fixed isolated tool execution; explicitly reviewed pinned artifact acquisition and bounded offline ZIP/tar.gz extraction without execution | A guide is not training or full language mastery; automatic third-party installs, unbounded archive extraction and generic post-processors are excluded |
| Goals | Durable text goal state, queue, bounded steps, attempts, recovery guidance and local derived receipt inbox | External side effects or unrestricted scheduled autonomous actions |
| Installation | Versioned verified source install, no overwrite, private workspace quickstart; Debian clean install independently tested | Automatic dependency/model installation, universal environment compatibility |
| GPU/CPU scheduling | Portable runtime has cooperative resource guard and optional shared FIFO; private isolated CPU/GPU cohort experimental proof | Dynamic cross-application resource arbitration and native scheduler production parity |
| Documents | Basic editable DOCX/XLSX creation and bounded text read; optional Cairo/Pango PDF creation and isolated Poppler extraction with explicit bounded page ranges | Complex document layouts, formulas, OCR, full visual QA |
| Assets, media and UI | Explicit recent-image signature selection, optional Bob 1.4 creation and structural inspection, Sculta 0.6.0 contact critique, Muslin 2.1.0 garment simulation and Ferracotta 0.2.0 creature exports; model-guided image and asset candidate parameters checked in real DFlash tests; direct FLUX2/Z-Image and atomic 1–4 image batches structurally tested | Full private graphical, music, asset-tool chains, aesthetic/lettering fidelity and proprietary/local user data redistribution |

## Verification baseline

- RC95 on the development Bazzite machine: 1,000 integrated tests passed with configured real toolchains and optional services, including native Blood and Rattle operations. RC42 separately demonstrated Graphify and Rust Analyzer together; RC63 demonstrated guided image proposals using DFlash. RC66 additionally verified isolated Gleam-to-JavaScript checking; RC68 verified headless FangEngine scenes; RC69 verified Odin with a dedicated Clang bundle; RC70 verifies nine tool recipes; RC71 verifies native Zig; RC72 adds real bilingual scoped multi-session retrieval; RC73 validates actual DFlash citation use.
- Independent RC99 clean Debian 13 installation: 328 manifest-listed files verified plus manifest, 886 tests passed and 178 optional real-tool tests skipped (1,064 total); fresh workspace initialized with zero grants and no model configured. This does not certify external hardware or compiler sandboxes on Debian.
- Independent RC110 clean Debian 13 / Python 3.12.16 installation: all 369 manifest-listed files verified; 1,044 applicable tests passed and 195 optional real-tool tests skipped (1,239 total). All five opt-in guide-only manifests registered and refused execution. No external runtime or local model was tested for this documentation-only release.
- Real SearXNG RC37 test used a temporary loopback provider on a separate host, returned distinct candidate sets for English and Japanese DFlash public queries, and was stopped afterward. Candidate lists aren't proof of truth or exhaustiveness.
- The private production environment is not modified simply because a public release passes.

Weights, secrets, private histories and third-party binaries are intentionally excluded. They are not a missing public source-code deliverable. A full-featured private environment requires additional independently installed tooling and explicit configuration.

For exact per-component usage and limits, follow the linked command guides in the README. For release history and source provenance, see [RELEASE.md](RELEASE.md) and [SOURCE-PROVENANCE.json](SOURCE-PROVENANCE.json).

RC57 adds model-guided selection of previously adopted fixed operations, with
separate reviewed execution and no model access to source bytes or local paths.

RC58 ports the native structural code search with explicitly scoped project
sources, pinned ast-grep, and independently checked source coordinates.

RC59 ports native code benchmarking through pinned Hyperfine with independent
expected output, repeated checks and alternating bounded timing blocks. C and
Rust exercised; C++ requires a working system compiler and linker.

RC60 ports native image planning and structural PNG receipt checks; generation
still requires the user's independently installed and manually started local
engine. Full native GPU execution/visual evaluation remains outstanding.

RC61 adds a direct, explicitly approved one-image GPU adapter using the
native SD CLI recipes, with pinned caller-installed engine and weights,
GPU resource checks and restricted local device mounts. Batch execution and
additional hardware/backend validation remain outstanding.

RC62 extends the direct image adapter to one-to-four-image generation via
verified all-or-nothing publication into a new directory; edit stays single.

RC63 adds local model natural-language image proposal with explicit locked
parameters and a separate reviewed generation step. The interpretation does
not execute the image engine.

RC64 adds native project-template operations and pinned adjacent runtime bundles
to the existing adopted skills registry; tested with Blood and its standard
library. Arbitrary post scripts / additional compiler-specific dependencies
remain outside this version.

RC65 adds the fixed compiled-ELF artifact path and larger bounded pinned bundles
for toolchains such as Rattle. Direct Rattle Rust-dialect and native examples
were checked; generic post scripts and other artifact formats remain separate.

RC66 adds fixed, dependency-free Gleam-to-JavaScript compilation and exact Node
output verification. Both executables are pinned; only generated local modules
are passed to the separate read-only run phase. Other Gleam packages, BEAM,
and arbitrary post-processors remain outside the scope.

RC68 adds fixed text script inputs for compiled ELF operations, separately
executed without the compiler or source. FangEngine/Rattlib headless scene
state, named-object output, quiet, movement and double-collection mutant
verified on a pinned compiler/library bundle. No Vulkan, full engine, audio,
multiplayer or visual-quality certification.

RC69 adds isolated Odin compilation with a dedicated pinned compiler and
minimal separately pinned Clang linker bundle. Correct, wrong-result and
invalid-code cases were checked. No arbitrary dependencies or host fallback.

RC70 adds six ready-to-review adopted-tool recipes with nine exact smoke
operations: Cargo Mutants, Difftastic, jq, HTML conversion, Lua and Rattle Guard.
No automatic activation or downloads; owner supplies a pinned executable and
explicitly adopts each manifest. A scan is not a formal proof.

RC71 adds isolated native Zig compilation with a dedicated bounded full
release tree and ReleaseSafe stripped build. Exact good/wrong/invalid cases
were checked; generic bundle limits are unchanged.

RC72 adds a scoped multi-session hybrid retrieval command: up to eight
reviewed independently pinned indexes, one query embedding on CPU,
weighted rank fusion and revalidation of all sources. No model submission
or unindexed tail retrieval; the native global incremental index is not imported.

RC73 connects scoped multi-session retrieval to the existing memory-chat
preview and exact approval. Only reviewed excerpts and indexed coverage
reach the selected local model; private index paths do not. Scope changes
and unapproved references are refused.

RC99 adds explicit source-only vendored Cargo tests in rootless Podman. Snapshot, package checksums, image identity, resource limits and isolation are checked; ordinary Cargo test summaries are not independent correctness proof. No container image or dependencies are shipped.

RC100 adds selected Git file review against HEAD and index, fixed raw blob reads and separate staged/unstaged textual differences; no staging, commit, push or model disclosure.

RC101 adds explicit owner notes in a separate private state store and optional interactive commands. Exact selected-note disclosure with revision/hash revalidation; no inferred memories, implicit access or private notes shipped.

RC102 adds a bounded direct offline local documentation search with explicit corpus, local line evidence, optional reviewed local-model answer and citation validation, adapted from native docfind ranking; no third-party docs distributed.

RC102 additionally adds exact owner-reviewed anonymous-inode file copy and directory creation. Move is intentionally not automated, even on one filesystem; copy is separate.

RC103 adds local durable goal receipt acknowledgments and bounded recent-image selection by verified signature and byte hash; no external notices, image decoding, labeling or automatic model disclosure.

RC104 corrects the recent-image selection limit, avoiding reading more candidates than required.

RC105 adds explicit one-shot quality jobs with durable reservation/result receipts over the existing eleven sandboxed adapters; not arbitrary or automatically scheduled processes. The legacy transfer helper is copy-only.

RC106 adds a narrow reviewed staged-only local Git commit helper, not general Git write authority. Unsupported repositories and uncertain outcomes are refused; no remote actions.

RC107 adds reviewed literal PNG rectangular lettering via an isolated local CPU renderer, conserving all decoded pixels outside the selected rectangle. This is not semantic vision or OCR.
