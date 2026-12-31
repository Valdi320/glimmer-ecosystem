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
