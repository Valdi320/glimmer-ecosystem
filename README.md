# Glimmer Core

**MIT-licensed, local-first assistant toolkit.** Reusable parts of the Glimmer ecosystem for local models, planning, memory, code verification and explicitly authorized tools. This is a portable public preview in development: it does not redistribute model weights, third-party inference engines, credentials, private projects or the full private deployment.

[Español](README.es.md) · [Install](INSTALL.md) · [First use](QUICKSTART.md) · [Capability inventory](ECOSYSTEM-PORTABILITY.md) · [Security](SECURITY.md) · [Releases](RELEASE.md)


**Start here: [Try Glimmer in five minutes](FIRST-FIVE-MINUTES.md)** — no model, GPU, Rust compiler or user-systemd needed. Review a proposed edit, see an altered edit refused, then apply only the exact reviewed change.

**[Watch the 75-second ProofGate demonstration (MP4)](https://github.com/Valdi320/glimmer-ecosystem/releases/download/v0.1.0-rc.97/glimmer-proofgate-demo.mp4)** · [Video source and observed outputs](https://github.com/Valdi320/glimmer-ecosystem/releases/download/v0.1.0-rc.97/glimmer-proofgate-demo-source.zip) · [Run the advanced example on compatible Linux](examples/proofgate/README.md).

The video shows recorded RC95 results on Bazzite and direct example runs on Debian, not a live model or proof of general intelligence. The RC95 clean Debian install passed 834 applicable tests (166 optional real-tool cases skipped); RC97 passed 1,034 integrated tests on the configured development PC. RC99 was also independently installed on Debian (886 applicable passed, 178 optional skipped). RC110 was independently installed on Debian 13 (1,044 applicable tests passed, 195 optional tests skipped). See [Contributing](CONTRIBUTING.md).

## Get started in three steps

1. **Install.** Linux, Python 3.11 or newer, no external Python dependencies for the core. Download a [reviewed preview RC111](https://github.com/Valdi320/glimmer-ecosystem/releases/tag/v0.1.0-rc.111) (clean Linux installation verified; RC110 independently installed on Debian 13; not a stable release) or another [versioned preview](https://github.com/Valdi320/glimmer-ecosystem/releases), verify its manifest using [INSTALL.md](INSTALL.md), and use that version's launcher. No sudo or overwriting another version.
2. **Create a private workspace.** From the installed directory, choose a new path you own:

   ```sh
   ./glimmer quickstart init --workspace /path/owned/glimmer --enable-guide python --enable-guide rust
   ./glimmer quickstart inspect --workspace /path/owned/glimmer
   ```

3. **Chat with your local model.** Start a compatible local endpoint or use the [optional llama-server adapter](RUNTIME.md) with your own legitimate files. Explicitly confirm local disclosure:

   ```sh
   ./glimmer quickstart chat --workspace /path/owned/glimmer \
     --endpoint http://127.0.0.1:18127 --model local --confirm-local-disclosure
   ```

No models, permissions or external services are installed or activated automatically. If your server needs authentication, pass the name of its existing environment variable with `--auth-env`; never paste the key into commands, repositories or chat.

## Capability guide

| Capability | Commands and documentation |
|---|---|
| Conversation and planning | `assistant`, `chat`, `route`, `plan` — [adaptive planning](SMART-PLAN.md), [chat](CHAT.md), [terminal](TERMINAL.md) |
| Plans supported by public evidence | `evidence-plan`, `research-evidence`, `research-pdf`, `web-evidence`, `artifact-fetch`, `archive-stage`, `local-search` — [research](RESEARCH.md), [evidence planning](EVIDENCE-PLAN.md), [optional search](LOCAL-SEARCH.md), [web evidence](WEB-EVIDENCE.md) |
| History and memory | `sessions`, `semantic-memory`, `semantic-index`, `semantic-multi`, `memory-chat`, `notes`, `session-transfer` — [sessions](SESSIONS.md), [memory](MEMORY.md), [context](CONTEXT-MEMORY.md), [owner notes](OWNER-NOTES.md), [private transfer](SESSION-TRANSFER.md), [multi-session hybrid retrieval](SEMANTIC-MULTI.md) |
| Recoverable goals | `goals`, `goal-step`, `goal-run`, `goal-inspect`, `goal-notices` — [goals](GOALS.md), [step](GOAL-WORKER.md), [run](GOAL-RUN.md), [recovery](GOAL-INSPECT.md) |
| Project tools | `permissions`, `tool-chat`, `project-map`, `project-git`, `project-git-diff`, `file-ops`, `structural-search`, `project-propose` — [permissions](CAPABILITIES.md), [model tools](TOOL-CHAT.md), [source map](PROJECT-MAP.md), [Git text review](PROJECT-GIT-DIFF.md), [change proposal](PROJECT-PROPOSE.md) |
| Approved writes | `patch`, `bundle-patch`, `save-code` — [single file](PROJECT-PATCH.md), [bundle](BUNDLE-PATCH.md), [save code](GUIDED-SAVE.md) |
| Languages and verification | `languages`, `skills`, `skill-recipes`, `skill-guided`, `code`, `qa`, `cargo-qa`, `project-cargo-qa`, `project-python-qa`, `vendored-cargo-qa`, `proof-qa`, `code-benchmark`, `script-qa`, `sql-qa`, `roc-qa`, `experimental-qa`, `koka-qa`, `flix-qa`, `proptest-qa`, `idris2-qa`, `criterion-qa`, `lean4-qa`, `verus-qa`, `kani-qa`, `quality-verify`, `quality-guided`, `gleam-qa`, `odin-qa`, `zig-qa`, `go-qa`, `check` — [28 guides](LANGUAGES.md), [guided code](GUIDED-CODE.md), [QA](QA.md), [C/C++ and Rust](COMPILED-LANGUAGES.md), [Cargo](CARGO-QA.md), [Project Cargo QA](PROJECT-CARGO-QA.md), [Project Python QA](PROJECT-PYTHON-QA.md), [Vendored Cargo QA](VENDORED-CARGO-QA.md), [JS/TS](SCRIPT-QA.md), [SQLite fixture QA](SQL-QA.md), [Go](GO-QA.md), [Roc](ROC-QA.md), [Bend2/Lobster](EXPERIMENTAL-QA.md), [Koka](KOKA-QA.md), [Flix](FLIX-QA.md), [Proptest](PROPTEST-QA.md), [Idris 2](IDRIS2-QA.md), [Criterion](CRITERION-QA.md), [Lean 4](LEAN4-QA.md), [Verus](VERUS-QA.md), [Kani](KANI-QA.md), [Quality verify](QUALITY-VERIFY.md), [Guided quality](QUALITY-GUIDED.md), [Gleam](GLEAM-QA.md), [ready-to-review skill recipes](SKILL-RECIPES.md), [Odin](ODIN-QA.md), [Zig](ZIG-QA.md), [headless game QA](SKILLS.md#fixed-headless-run-script-rc68) |
| Code and graph navigation | `lsp-qa`, `rust-lsp`, `project-rust-lsp`, `graphify-query`, `graphify-build` — [C/C++](LSP-QA.md), [Rust](RUST-LSP.md), [Graphify](GRAPHIFY.md) |
| Asset structure | `bob-inspect`, `bob-build`, `bob-export`, `bob-guided`, `sculta-qa`, `muslin-qa`, `ferracotta-qa`, `asset-guided` — [Bob assets](BOB-ASSET.md), [Sculta contact QA](SCULTA-QA.md) |
| Installation and diagnosis | `quickstart`, `documents`, `install`, `doctor`, `runtime` — [first use](QUICKSTART.md), [install](INSTALL.md), [diagnosis](DOCTOR.md), [runtime](RUNTIME.md) |

Run `./glimmer COMMAND --help` for exact options. Compilers, Graphify, Rust Analyzer, SearXNG and the inference engine are explicitly configured optional dependencies, not bundled.

## What verification means

Normal tests use synthetic data, mocked model packets and temporary files. Opt-in real QA requires compatible Linux namespaces, cgroups and explicit toolchains; isolation is not disabled to force a test.

```sh
python3 -B -m unittest discover -s tests -v
rustc --edition=2024 -F unsafe-code --test rust/main.rs -o constraints-tests
./constraints-tests
```

Two stable reviews from the same model do not certify a plan or its implementation. A checked quotation is not a truth guarantee. Static graph relations are not executed program behavior; Graphify and Rust Analyzer can complement each other when evidence is incomplete. Universal accuracy, exhaustive web research, arbitrary project builds and unsupervised autonomous actions are not certified. See the [verified capability inventory](ECOSYSTEM-PORTABILITY.md).

## License and contributions

MIT covers the original project code and adapted original guides. External tools and models keep their own licenses. Do not publish private sources, credentials, real graphs or dialogue records. Reproducible reports in [Issues](https://github.com/Valdi320/glimmer-ecosystem/issues) are welcome.

[Muslin garment candidates / prendas](MUSLIN-QA.md).

[Ferracotta creature candidates / criaturas](FERRACOTTA-QA.md).

[Guided assets / assets guiados](ASSET-GUIDED.md).

[ProofGate regression evidence / evidencia de regresión](PROOF-QA.md).

[Documents / documentos](DOCUMENTS.md).

[Semantic memory / memoria semántica](SEMANTIC-MEMORY.md).

[Custom skills / habilidades propias](SKILLS.md).

[Structural code search](STRUCTURAL-SEARCH.md): optional ast-grep runtime.

[Equivalent-output performance comparison](CODE-BENCHMARK.md) using optional Hyperfine.

[Local image planning and structural PNG verification](IMAGE-PLAN.md): `image-plan`, `image-latest` (external local image engine required).

`image-engine`: optional one-to-four-image local SD CLI execution, with reviewed plan, pinned engine/weights and cooperating GPU lease ([guide](IMAGE-PLAN.md)).

`image-guided`: review-only local model interpretation of natural-language image requests ([guide](IMAGE-PLAN.md)).

[Project Git status / Estado Git de proyecto](PROJECT-GIT.md) — explicit read-only offline inspection.

[Verified artifact acquisition / Descarga verificada](ARTIFACT-FETCH.md) — explicit exact SHA-256 and size; no automatic execution.

[Inert archive staging / Extracción aislada](ARCHIVE-STAGE.md) — reviewed ZIP/tar.gz, no execution.

`local-docs`: [Local documentation search / búsqueda documental local](LOCAL-DOCS.md).

`file-ops`: [Reviewed local file operations / Operaciones locales revisadas](FILE-OPS.md).

`goal-notices`: [Local goal receipts / Avisos locales](GOAL-NOTICES.md).

`image-label`: [Reviewed CPU-only literal PNG lettering](IMAGE-LABEL.md), preserving decoded pixels outside the rectangle.

`image-latest`: [Recent local images / Imágenes recientes](IMAGE-LATEST.md).

- `quality-jobs`: [Durable quality jobs](QUALITY-JOBS.md): exact reviewed one-shot checks with persistent receipts; no automatic retry or arbitrary shell.

`project-git-commit`: [Reviewed staged-only local Git commits](PROJECT-GIT-COMMIT.md).

[Optional tool reference guides](TOOL-GUIDES.md): Patina, Game Assets, Outprinted, Remaster and llama.cpp; manual guide-only adoption, no runtime permission.
