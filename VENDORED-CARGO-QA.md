# Vendored Cargo QA (RC99)

This optional local adapter runs tests for a dedicated single-package Rust library with existing vendored crates.io dependencies. It does not download the image or dependencies and does not require a model. Linux rootless Podman at /usr/bin/podman and a locally installed, trusted image containing Rust, Cargo and standard shell utilities are required. The image is selected by its exact 64-character local image ID, not a mutable tag.

Prepare a dedicated source-only folder containing Cargo.toml, Cargo.lock v3 or v4, src/lib.rs, any additional Rust modules and test files, the complete vendor/ tree, and this exact .cargo/config.toml:

```toml
[source.crates-io]
replace-with = "vendored-sources"
[source.vendored-sources]
directory = "vendor"
```

Preparation of dependencies is separate and must be reviewed by the owner. The adapter does not invoke cargo vendor. Existing build output, project metadata, unrelated files, symlinks, hardlinks, local/Git dependencies, workspaces, arbitrary root build scripts and custom Cargo configuration are refused. Vendor contents must match the per-file checksums and package names, versions and registry checksums in Cargo.lock. This only checks consistency of the supplied local bundle; it is not independent registry authenticity or a review of crate code. A full reviewed dependency inventory and a trusted image remain essential.

Replace the illustrative path and image ID below with your actual values:

```sh
./glimmer vendored-cargo-qa preview <<'JSON'
{"root":"/tmp/my-reviewed-source-only-project","image_sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","suite":"lib","seconds":60}
JSON
```

The preview has no execution. Inspect the root, folder identity, image, suite, deadline, digest and counts. Only if you accept those exact inputs, use the same JSON with:

```sh
./glimmer vendored-cargo-qa run --approve EXACT_APPROVAL_FROM_PREVIEW --confirm-execution
```

Provide the exact same JSON on standard input. Changes require new review. The suite can be lib or tests. Limits: 10–120 seconds for Cargo, one Cargo job, 2 CPU cores (container bound), 2 GiB memory with no extra swap, 128 processes, bounded file and output size. A temporary copy is the only project mount, read-only, with separate writable tmpfs; no network, host secrets, privileged mode, shared host PID/IPC/UTS namespace, hardware or host fallback. The adapter validates inspected configuration and container startup checks. Owned test containers are removed; the original source is rechecked. Runtime and container engine vulnerabilities still exist; use a trusted image and dependencies, not an arbitrary hostile project.

Results are Cargo-reported outcomes. A success is labeled tests_reported_pass, not a proof of independent assertions, full program correctness or security. A deliberately falsified test suite can report success. The only execution is the reviewed isolated test workload, including dependency build code; no deployment or original-project edits.

RC99 real optional tests used a local rootless container on Bazzite with an existing offline itoa 1.0.18 vendor dependency. Both fixed suites returned passing tests; a mutated function was rejected by its tests, and a damaged vendor file was refused before execution. No external crate or image is distributed. Default tests verify schema, changes, source safety and output/status classification without Podman.
