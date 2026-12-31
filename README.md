# Glimmer Core

**Local-first assistant toolkit, released under MIT.** This public preview adapts reusable parts of the existing Glimmer ecosystem into an installable Linux package. It does not redistribute a model, inference engine, compiler, personal data or the complete private deployment. Goose and Loop are not included.

[Español](README.es.md) · [Install](INSTALL.md) · [Release history](RELEASE.md) · [Portability inventory](ECOSYSTEM-PORTABILITY.md) · [Security](SECURITY.md)

## Start here

Linux, Python 3.11+ (standard library only). Download a trusted release and verify its manifest digest; follow [INSTALL.md](INSTALL.md) for a version-specific offline install. No sudo, model download or dependency installation is performed. Choose explicit private directories for user data.

From an extracted trusted source tree:
```sh
python3 -B -m glimmer_core --help
python3 -B -m glimmer_core route 'Analiza la concurrencia a fondo, sin internet' --tokens 800
```
For a local model, provide a trusted loopback OpenAI-compatible endpoint. You can start your own service or use [the optional compatible llama-server runtime](RUNTIME.md) with your own legally obtained engine and model. The adapter has resource guards and a tested DFlash2 CUDA profile; it does not redistribute engines, alter drivers or install weights. For authenticated endpoints supply your own environment-variable name via `--auth-env`; never commit keys.

## What you can do

| Command | What it does |
|---|---|
| `assistant` | [Adaptive planning and conversation](SMART-PLAN.md): default intelligent mode, individual and constant planning, bounded review and explicit exit. |
| `chat`, `sessions` | [Local text sessions](CHAT.md), [storage and recovery](SESSIONS.md), [lexical memory](MEMORY.md) and [explicit contextual memory](CONTEXT-MEMORY.md) with verifiable source references. |
| `plan`, `route`, `check` | Read-only design, effort/routing inspection, finite formal constraints verified by the optional trusted Rust solver. |
| `permissions`, `tool-chat` | [Scoped read-only project permissions](CAPABILITIES.md) and [explicit local-model tool conversation](TOOL-CHAT.md). |
| `languages`, `code` | [27 language/companion guides](LANGUAGES.md) and [guided single-file programming](GUIDED-CODE.md) with separately approved QA. |
| `qa` | [Isolated source QA](QA.md), including [C and linked Rust tests, C++ compile checks](COMPILED-LANGUAGES.md) using explicit trusted installed toolchains. |
| `goals`, `goal-step`, `goal-run` | [Durable goal state](GOALS.md), [one-step recovery](GOAL-WORKER.md), [bounded multi-step text work](GOAL-RUN.md). |
| `runtime`, `install` | [Explicit local runtime](RUNTIME.md) and [verified offline installation](INSTALL.md). |
| `quickstart`, `doctor` | [Fresh workspace and first conversation](QUICKSTART.md), [diagnosis](DOCTOR.md). |
| `patch`, `bundle-patch`, `save-code` | [Guarded batch edits](BUNDLE-PATCH.md) and [reviewed source saving](GUIDED-CODE.md). |
| `cargo-qa`, `lsp-qa`, `script-qa`, `go-qa` | [Cargo](CARGO-QA.md), [Clangd](LSP-QA.md), [Node/TS](SCRIPT-QA.md), [Go](GO-QA.md). |
| `goal-inspect`, `project-map` | [Recovery inspection](GOAL-INSPECT.md) and [scoped source map](PROJECT-MAP.md). |
| `web-evidence`, `research-evidence`, `local-search` | [Public URL evidence](WEB-EVIDENCE.md), [local synthesis](RESEARCH.md), [optional search](LOCAL-SEARCH.md). |

Run `COMMAND --help` for options. A chosen model must support the requested local API and compatible tool-call format. A stable plan is a design that passed two reviews from the same model, not proof or completed implementation. Passing independent QA cases establishes only those cases. A goal receipt records text and reservation, not external successful work.

### Example conversation

```sh
python3 -B -m glimmer_core sessions --store /path/to/private-session-store init
python3 -B -m glimmer_core assistant --interactive \
  --store /path/to/private-session-store \
  --endpoint http://127.0.0.1:8080 --model YOUR_LOCAL_MODEL
```

The current public assistant does not execute plans automatically. It does not search the web. Separate commands require explicit project scopes and QA approval. For C++ linked execution, a system g++ is required; the tested Zig path remains compile-only.

### Optional finite solver

```sh
rustc --edition=2024 -F unsafe-code -O rust/main.rs -o constraints-solver
python3 -B -m glimmer_core check --solver ./constraints-solver --problem 'Dos cantidades suman 10. Una vale 4. ¿Cuánto vale la otra?' < examples/constraints.json
```
Expected finite-model result: 6. The solver may report unknown; only pass trusted executables.

## Verification and limits

```sh
python3 -B -m unittest discover -s tests -v
rustc --edition=2024 -F unsafe-code --test rust/main.rs -o constraints-tests
./constraints-tests
```
The regular suite uses synthetic data and mocked model packets; optional real QA requires compatible Linux namespaces, cgroups and explicit toolchains (see [QA.md](QA.md)). Real local DFlash2 tests and independent Debian installation evidence are recorded in [RELEASE.md](RELEASE.md). This is not a guarantee of other models, hardware or general mastery.

Not yet included: semantic graph indexing, full project writes/builds, external web/asset services, full GUI, cross-application resource arbitration and full autonomous multi-tool workflow. Original private data, model weights, engines, credentials and project-specific adapters are deliberately excluded.

MIT applies to original project code and adapted original guides ([LICENSE](LICENSE)). External toolchains and references retain their own licenses. [SOURCE-PROVENANCE.json](SOURCE-PROVENANCE.json) records source fingerprints and adaptations.

## Guarded project file changes
See [PROJECT-PATCH.md](PROJECT-PATCH.md). An operator may separately preview and approve the exact creation or replacement of one text file. No model write permission, automatic deletion or overwrite during creation.

## Save guided programming results
See [GUIDED-SAVE.md](GUIDED-SAVE.md). Separately preview and approve the exact generated source JSON result for a single authorized file. No model write authority or new QA claim.

**Local diagnosis:** run `glimmer doctor` (optional `--json`). See [DOCTOR.md](DOCTOR.md); no model, compiler or installation is started.

**Multi-file Rust QA:** glimmer cargo-qa checks an explicitly supplied dependency-free library offline. See [CARGO-QA.md](CARGO-QA.md).

**Approved multi-file changes:** glimmer bundle-patch previews up to eight changes; exact approval and per-file application. See [BUNDLE-PATCH.md](BUNDLE-PATCH.md).

**Recover a text goal:** glimmer goal-inspect reports observed attempts without changing state; [GOAL-INSPECT.md](GOAL-INSPECT.md).

**C/C++ source navigation:** glimmer lsp-qa uses explicit trusted Clangd to obtain bounded hover and definition. See [LSP-QA.md](LSP-QA.md).

**JavaScript and TypeScript QA:** glimmer script-qa runs explicit one-file Node/native TypeScript checks and exact cases. See [SCRIPT-QA.md](SCRIPT-QA.md).

Guide-backed JavaScript and native TypeScript generation now supports the same explicit independent oracle workflow and guarded save. See [GUIDED-CODE.md](GUIDED-CODE.md).

**Explicit project map:** glimmer project-map collects selected file hashes and Python AST declarations under existing read permissions. See [PROJECT-MAP.md](PROJECT-MAP.md).

**Public URL evidence:** glimmer web-evidence explicitly retrieves a bounded public HTTPS text page, no proxy, login or redirects. See [WEB-EVIDENCE.md](WEB-EVIDENCE.md).

**Local evidence research:** glimmer research-evidence reads explicitly selected public sources and synthesizes one local report with checked IDs and exact excerpts. See [RESEARCH.md](RESEARCH.md).

**Optional search:** glimmer local-search queries an explicitly configured local SearXNG service, returning untrusted candidates. See [LOCAL-SEARCH.md](LOCAL-SEARCH.md).

**Go QA:** glimmer go-qa checks an explicitly supplied standalone file and exact cases offline. See [GO-QA.md](GO-QA.md).

Guide-backed Go generation now includes explicit approved offline QA and guarded save. See [GUIDED-CODE.md](GUIDED-CODE.md).

**First use:** glimmer quickstart init creates a fresh private workspace and glimmer quickstart chat starts an explicit local conversation. See [QUICKSTART.md](QUICKSTART.md).

**Private dialogue transfer:** glimmer session-transfer previews an explicit private export and imports a checked dialogue into a new ID. [SESSION-TRANSFER.md](SESSION-TRANSFER.md).

**Project change proposal:** glimmer project-propose reads explicitly granted files and produces an independently reviewed replacement bundle. See [PROJECT-PROPOSE.md](PROJECT-PROPOSE.md).

**Evidence-backed design:** glimmer evidence-plan combines explicitly selected public sources, the existing successive critical reviews and checked claim references per step. See [EVIDENCE-PLAN.md](EVIDENCE-PLAN.md).

**Optional Graphify:** glimmer graphify-query queries a selected, explicitly granted graph through an existing trusted Graphify installation in an offline sandbox. See [GRAPHIFY.md](GRAPHIFY.md).

**Build optional Graphify artifact:** glimmer graphify-build extracts an explicit code-only snapshot offline via separately installed Graphify, without writing the original projects. See [GRAPHIFY.md](GRAPHIFY.md).

**Rust Analyzer:** glimmer rust-lsp performs bounded read-only hover and definition queries within an explicit Rust crate snapshot. See [RUST-LSP.md](RUST-LSP.md).

**Use the Rust and Graphify tools together:** explicitly opt in to both in glimmer tool-chat; see [GRAPHIFY.md](GRAPHIFY.md) and [RUST-LSP.md](RUST-LSP.md).
