# Inventory: current ecosystem versus portable release

| Capability | Portable release status | Proposed next work |
|---|---|---|
| Effort, restriction and context routing | Published pure selector | Preserve regression cases |
| Adaptive planning and critical review | Published read-only plan CLI, bounded reviews | Real-model integration tests in user's own environment |
| Finite formalization / constraint solver | Published Python validator and Rust solver | Extend only with demonstrated test cases |
| Model profiles / strict argument decoding | Published validators, local-only model API | Generic explicit configuration; no model downloads |
| Local file guards | Published FD-based helpers | Maintain safe caller paths and permission checks |
| Session persistence / recovery | Published: new local store, accumulated text, single previous revision, explicit migration | Review limits before extending; keep existing canonical model |
| Local history retrieval / topics | Original code has deterministic topic labels, source references, privacy filters and disposable derived indexes | Port pure filter/search routines separately, retain privacy semantics; no imported history or index |
| Semantic/hybrid memory | Original implementation uses a local external indexing/vector adapter and dependencies | Keep separate; audit licenses and enable optional adapters only, no redistributed binaries |
| Goal persistence / pause, resume, replacement queue and checkpoints | Original session module contains these, not published | Extract validated data transitions; synthetic closed-world state tests before enabling effects |
| Tool dispatch / capability and project scoping | Original coupled capability, tool and catalog code, not published | Explicit configuration and independently audited allowlist; remove all catalog assumptions, never distribute user's permissions |
| Project context and graph indexing | Installed environment-specific catalogs and graph adapters, not published | Generic empty configuration; third-party adapters not included by default |
| Code QA, Rust checks, code lab, patch guards, documentation and LSP adapters | Original modules not included | Prioritize pure parsers and verifiers, review execution boundaries and provenance before porting |
| Evidence and tool activity receipts | Original session and tool modules not included | Synthetic fixtures and explicit bounded input, no real receipts |
| Startup/GPU supervision, terminal UI, model adapters | Installation-specific and external dependencies, not included | Portable launch profiles only after real hardware matrix and safe configuration tests |
| Web research, images, assets, external services | Installation-specific tools and external packages, not included | Document optional integrations only; no secrets, service state or third-party assets |

This inventory describes capabilities identified from original module boundaries, not claims that all have been reproduced or tested in the portable distribution. This release intentionally avoids duplicating the full memory/index implementation.
