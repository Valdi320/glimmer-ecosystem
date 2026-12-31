# Scope and security

This edition does not execute plans, connect to public APIs or search the internet. It has no bundled model, credentials or user history. An optional runtime command launches only an explicitly chosen trusted local llama-server and monitors resources; it does not install drivers or coordinate arbitrary programs that ignore its cooperative lock. You authorize every explicit local API endpoint, engine and solver executable yourself.

The CLI directly uses HTTP on numeric loopback; localhost is normalized to 127.0.0.1. It refuses redirects, unexpected tools and incomplete model text, bounds payload sizes, and does not dispatch model tool calls. The optional key is read from the explicitly named environment variable and sent to that local endpoint only. Keep the model server trusted and correctly configured. No claim is made that another process listening on loopback is trustworthy.

The file primitives anchor operations to directory descriptors and reject symlinks. They are **not a complete access-control sandbox**; a caller must authorize each path. The planning CLI only reads stdin and, if requested, creates a new output file (no overwrite). Explicit session, goal and chat commands write only the caller-selected private store; the runtime writes its private log and uses a caller-selected private key file. The explicit trusted solver path is executed to solve finite constraints. Neither the CLI nor solver executes arbitrary model-proposed commands.

The planner's stable status means the configured model supplied two consecutive stable reviews, not that the plan is correct or has been implemented. Finite constraint results certify the given formalization and bounded solver result; they do not prove all real-world facts or all possible interpretations.

The public edition does not ship private project action handlers, arbitrary tools, cross-application GPU orchestration, credential storage, or the full private supervisor and audit pipeline. Do not mix it with private data by copying a live installation.

RC6 adds explicit read-only scoped project capabilities. The operator must choose and grant the scope. It cannot grant permissions to the model automatically. Never expose registry management to a model; source data may contain unrecognized secrets. See CAPABILITIES.md.

RC7 offers an optional bounded source laboratory. It requires a trusted local Linux toolchain and sandbox preflight; never falls back to executing user source on the host. See QA.md for mount, scope and output limits; this is not protection against kernel vulnerabilities.

RC8 tool chat requires explicit operator-selected grant, operation allowlist and local disclosure confirmation. Treat source observations as untrusted; permission checks are independent of model output. No automatic persistence, shell or writes. A local endpoint must itself be trusted.

RC10 generated source is untrusted. QA is explicitly operator-approved for scope and repair count; only the RC7 bounded isolated laboratory can execute Python test cases. No execution fallback or implicit permission.

RC11 installer verifies exact manifest bytes against the digest independently supplied by the operator. A digest does not authenticate authorship. Choose a trusted extracted source, an existing explicit version parent, and direct launcher paths; no auto-upgrade, sudo or state migration.

RC12 text-step worker requires explicit disclosure to a trusted local API. A reservation is charged before the model request, including uncertain failure; recovery never automatically repeats a model request. Do not roll back a stale goal ledger.

RC13 bounded text chaining does not expand permissions. Each step uses the separately locked, durable RC12 worker and stops on state changes or uncertainty. New run ID and current revision require a deliberate operator decision.

RC14 adds explicit trusted Zig directory in read-only sandbox mounts and a fixed Rust linker shim, not arbitrary commands. Optional longer compilation wall time does not raise CPU, memory, process or device permissions.

RC15 routing selects planning effort only, never permissions. The interactive modes are transient and intelligent is restored on restart. The assistant does not execute plans or automatically research the Internet.

RC16 contextual memory sends only explicit selected, previewed evidence to a trusted local API. Changed sources, session scope or approval stop disclosure. Pinned hashes identify bytes, not truth; historical text is untrusted.

RC17 project patch grants no model permissions. Human approval binds exact bytes, scope and target identity. Replacement cannot guarantee atomic CAS against non-cooperating same-UID writers; creation uses Linux no-replace rename with no fallback. Inspect uncertain outcomes; never retry automatically.

RC18 save binds the exact supplied result bytes, preview and file identity; it never grants automatic model write access, certifies QA from JSON, or executes generated source.
