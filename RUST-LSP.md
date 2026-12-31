# Optional Rust Analyzer source queries

This adapter uses a separately installed, explicitly trusted Rust Analyzer executable and a Rust toolchain containing rust-src. It accepts a small explicit dependency-free crate snapshot, does not use Cargo project discovery or install any dependencies, and returns bounded hover and definition results for selected source files only. It complements Graphify's static extraction.

Example:

```sh
printf '%s\n' '{"files":{"src/lib.rs":"mod util;\npub fn calculate(x: i32) -> i32 { util::twice(x) }\n","src/util.rs":"pub fn twice(x: i32) -> i32 { x * 2 }\n"},"crate_root":"src/lib.rs","edition":"2021","file":"src/lib.rs","line":1,"character":40,"operation":"definition"}' |
  glimmer rust-lsp --rust-analyzer YOUR_TRUSTED_RUST_ANALYZER --rust-toolchain YOUR_RUST_TOOLCHAIN
```

The position is zero-based LSP UTF-16. Supported Rust editions are 2021 and 2024. The explicit crate root must be one of up to eight selected Rust files, within 80,000 bytes total. The adapter generates a small rust-project.json for the selected source graph, following [Rust Analyzer's non-Cargo project format](https://rust-analyzer.github.io/book/non_cargo_based_projects.html). It disables build scripts, procedural macros, automatic checking and Cargo network access; the sandbox is mandatory. Source files are read-only, no production file is changed and no server-initiated edit or command request is accepted. Definitions outside the supplied sources, self-locations, absent responses and invalid positions are not certified.

Rust Analyzer's own implementation is not redistributed. The verified local combination was Rust Analyzer 0.3.3170 standalone and Rust 1.101.0 with rust-src. The first experiment revealed a rustc configuration probe failure at the current task cap; pinning Rust Analyzer to one CPU core removed that failure without raising the process/memory limits. Real cross-module Rust definition, hover and unknown-symbol cases passed. This proves the selected static definition, not arbitrary dependencies, macro expansion, execution or full-project correctness.

## Opt-in verification

```sh
GLIMMER_RUST_LSP_REAL=1 GLIMMER_RUST_ANALYZER=YOUR_TRUSTED_RUST_ANALYZER \
  GLIMMER_QA_RUST_TOOLCHAIN=YOUR_RUST_TOOLCHAIN \
  python3 -m unittest discover -s tests -p test_rust_lsp_real.py
```

See also [LSP-QA.md](LSP-QA.md) for the existing C/C++ adapter and [GRAPHIFY.md](GRAPHIFY.md) for graph extraction.

## Use granted files directly (RC40)

For a project rather than pasted source text, first use the existing capability registry to explicitly grant read access to a narrow source folder. The project variant reads only the selected relative Rust paths, not the entire project. Select a root crate file and position:

```sh
printf '%s\n' '{"paths":["src/lib.rs","src/util.rs"],"crate_root":"src/lib.rs","edition":"2021","file":"src/lib.rs","line":1,"character":40,"operation":"definition"}' |
  glimmer project-rust-lsp --registry YOUR_REGISTRY --grant YOUR_READ_GRANT \
    --rust-analyzer YOUR_TRUSTED_RUST_ANALYZER --rust-toolchain YOUR_RUST_TOOLCHAIN --confirm-trusted-runtime
```

The same eight-file and 80,000-byte caps apply before disclosing source to the isolated local analyzer. The grant identity and source digests are rechecked after the query, and a response is accepted only when its input digest map matches the observed source snapshot. Concurrent changes or revocation cause refusal, not an outdated result presented as current. This is not an atomic filesystem snapshot or proof of behavior. The result remains read-only and no production actions or automatic model calls occur.

## Let the local model use the tool (RC41)

The bounded read-only tool conversation can also advertise Rust Analyzer to the local model. It is not enabled by default, does not create an additional persistent capability and requires the existing `project_read` grant, explicit per-turn allowlist, trusted tool paths and separate local disclosure confirmation. For example:

```sh
printf '%s' 'Find the definition of twice in the selected Rust crate.' |
  glimmer tool-chat --registry YOUR_REGISTRY --grant YOUR_READ_GRANT --allow project_rust_lsp \
    --confirm-local-disclosure --confirm-trusted-runtime \
    --rust-analyzer YOUR_TRUSTED_RUST_ANALYZER --rust-toolchain YOUR_RUST_TOOLCHAIN \
    --endpoint http://127.0.0.1:8080 --model YOUR_LOCAL_MODEL --seconds 120
```

The model can propose a bounded read-only operation with the selected relative Rust paths, root crate, edition, queried file, zero-based LSP position and hover/definition choice. The host checks the original grant identity inside the read lock, checks the source hashes again afterward, and sends a bounded, hashed observation to the model. A revoked or replaced grant, unknown operation, repeated request, malformed arguments or insufficient remaining time prevents the call or disclosure. This does not authorize file changes, command execution or external service calls. The model's eventual answer is not a guarantee of Rust program correctness.

Real local DFlash test: the model invoked the Rust Analyzer tool once on a synthetic permitted two-file crate, correctly gave src/util.rs, line 0, characters 7–12 and identified that no runtime execution was verified. The tool result carried a checked SHA-256 receipt.
