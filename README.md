# Glimmer Core — portable preview

**Independent, local-first assistant design and verification toolkit.** This is a deliberately reduced edition of our private Glimmer ecosystem, not a model or a copy of the complete personal installation. It includes actual reusable logic from the planner, routing and validators, with a new read-only CLI for use with a locally running model. It does not include Goose or Loop.

## What works in this edition

- `route`: pure effort classification, context recommendation (when you supply measured token counts), and detection of explicit local-only/no-tool requests.
- `plan`: asks your local model for a structured design and refutes it iteratively using separate review calls to the same configured model (not an independent second model). It validates each revision, preserves the last valid candidate, detects repetition, requires two stable reviews, and stops on bounded review/call counts and a time budget checked between calls (socket timeout during calls). Stable design is **not** proof that a future implementation works. This port cannot execute plans and does not run tools/web searches.
- `check`: validates explicitly supplied finite logical constraints against the original bounded Rust constraint solver and checks witness validity independently in Python. Its outcome is conditional on the formalization; it is not a guarantee of correct interpretation of natural language.
- Library modules: low-level, directory-FD-anchored file operations; model packet and JSON argument validators; pure text helpers; tool-group selection. The selector only recommends schema names. This release intentionally does not implement the private tool registry or execute arbitrary shell commands.

## Requirements

Linux with Python 3.11+ (standard library only). For `check` and the solver tests, Rust stable with Rust 2024 edition and a system linker. No package download is required for offline route/validation tests.

For `plan`, **start your own local OpenAI-compatible inference server first**, configured to listen only on loopback and with your own legally obtained model. This toolkit does not download model weights, manage GPU allocations, or launch DFlash/llama.cpp/NInfer. The server must implement `POST /v1/chat/completions`, non-streaming text responses. Model-specific reasoning settings are off unless explicitly enabled. Endpoint must be explicit HTTP loopback, with no redirects or proxy.

## Quick start (from the repository root)

```sh
python3 -m glimmer_core.cli --help
python3 -m glimmer_core.cli route 'Analiza la concurrencia a fondo, sin internet' --tokens 800
python3 -m glimmer_core.cli plan --endpoint http://127.0.0.1:8080 --model YOUR_LOCAL_MODEL 'Diseña un plan verificable de inventario para una aplicación pequeña'
```

For protected local servers pass an environment variable name via `--auth-env LOCAL_MODEL_KEY`; set that variable yourself. Never place keys in a repo. The endpoint remains local; no automatic discovery. A model may still have its own external connections: use a genuinely local server.

Optional `--output PLAN.json` creates a new file only (refuses existing files). Output `stable_design` means the model gave two successive stable reviews; output `incomplete_design` retains any valid latest candidate and returns exit code 3. The tool never executes the plan. To adjust bounded budgets see `plan --help`.

### Verify a finite formalization locally

```sh
rustc --edition=2024 -F unsafe-code -O rust/main.rs -o constraints-solver
python3 -m glimmer_core.cli check --solver ./constraints-solver --problem 'Dos cantidades suman 10. Una vale 4. ¿Cuánto vale la otra?' < examples/constraints.json
```

Expected finite-model result: 6. The solver is bounded and may report unknown. Only pass trusted executables to `--solver`.

## Tests

```sh
python3 -m unittest discover -s tests -v
rustc --edition=2024 -F unsafe-code --test rust/main.rs -o constraints-tests
./constraints-tests
```

The Python suite uses only harmless synthetic fixtures, temporary directories and a local mock API. It does not use a commercial API or real model. No claim is made about model quality on other hardware.

## Deliberately excluded

Private deployment, personal conversations and memories, project catalogs and graphs, project-specific integrations, model files, engine binaries, adapters tied to one machine, secrets/configuration/history, other software, media, installer, GPU/resource supervisor, and sealed internal auditor. The full autonomous workflow, DFlash inference and the operator's complete tool ecosystem are **not included**. This candidate is not a replacement for the private assistant. Do not copy private installations into this repository.

## License and name

MIT for original project code, as selected by the owner; see LICENSE. No model or third-party dependency is redistributed. This independent toolkit does not claim affiliation with model vendors. See SOURCE-PROVENANCE.json for source fingerprints and exact portability adaptations; RELEASE.md explains the included and excluded functionality. [Resumen en español](README.es.md).

## Local session storage
See [SESSIONS.md](SESSIONS.md) and [ECOSYSTEM-PORTABILITY.md](ECOSYSTEM-PORTABILITY.md). This adds local private text storage and explicit recovery, not semantic memory.

## Local lexical memory
See [MEMORY.md](MEMORY.md) for private local search, verified source retrieval and topic grouping. No model or index is started.

## Durable local goals
See [GOALS.md](GOALS.md) for a manual durable goal state machine. No goal is executed automatically.

## Local model runtime and normal chat
See [RUNTIME.md](RUNTIME.md) to start your own explicitly configured local server under resource guards, and [CHAT.md](CHAT.md) to converse and continue a selected local session. No model or engine is included. This is not the full private automation/authorization supervisor.

## Explicit project permissions
See [CAPABILITIES.md](CAPABILITIES.md). RC6 adds an empty owner-managed registry with scoped read-only list, read and literal search. No model-driven tool dispatch or project writes.

## Offline source quality laboratory
See [QA.md](QA.md). RC7 adds explicit single-file compilation and test cases in an isolated, resource-limited Linux environment. Python and Rust metadata compilation verified; no free shell, no live project writes, no automatic model dispatch.

## Local model conversation with scoped tools
See [TOOL-CHAT.md](TOOL-CHAT.md). Explicit local disclosure, bounded read-only actions, verified observation receipts. No shell, writes or automatic session history.

## Portable language learning guides
See [LANGUAGES.md](LANGUAGES.md). 27 original adapted guides and references, explicit local registry, source provenance and synthetic exercises. No compilers included or automatic mastery claim.

## Guided single-file programming
See [GUIDED-CODE.md](GUIDED-CODE.md). Explicit enabled language guide, model-generated source draft and separately authorized isolated QA with independent user-provided cases. Limited corrections; no project writes.

## Offline installation and unified launcher
See [INSTALL.md](INSTALL.md). Verify a freshly extracted release with its independently obtained manifest digest, copy to a new version-specific directory, and use its direct launcher. No network, sudo, credentials, or automatic state creation.

## Explicit durable goal step
See [GOAL-WORKER.md](GOAL-WORKER.md), or `glimmer goal-step --help`. Reserve the bounded time before a single local model call. Recover explicitly without repeating a possibly executed call; no automatic queue or tools.

## Bounded multi-step text goals
See [GOAL-RUN.md](GOAL-RUN.md). Explicitly chain 1–8 local text steps, each conservatively budgeted and durable. No automatic retries, external actions or queue start.

## Compiled language verification
See [COMPILED-LANGUAGES.md](COMPILED-LANGUAGES.md). Explicit already installed trusted Zig/Rust toolchains enable C tests, C++ compile checks and Rust linked user-case tests. Default compilation cap 10s; optional up to 20s, unchanged resource limits.
