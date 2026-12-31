# Criterion function benchmark QA (RC88)

The existing Hyperfine integration measures complete programs. This fixed Criterion 0.7.0 profile measures individual Rust functions in a single process, with warmup, raw iterations/times and reported 95% confidence intervals. Both versions must match independent expected outputs before any timing and again after both timing rounds. Run order is baseline/candidate, then candidate/baseline in a fresh output directory to reduce ordering bias. Ten samples per variant in each round; a 500 ms warmup and 1 s measurement target for each. The harness uses black_box, fixed Rust opt-level 1 and checked arithmetic. This is measured evidence under this profile, not a guarantee of application speedup or FPS. The verdict only labels observed faster results if both rounds have disjoint median intervals and at least 5% median difference; otherwise it is inconclusive.

```json
{"baseline":"pub fn evaluate(x:i64)->i64 {x*2}","candidate":"pub fn evaluate(x:i64)->i64 {x+x}","cases":[{"input":0,"expected":0},{"input":17,"expected":34},{"input":-2,"expected":-4}],"benchmark_input":17}
```

Both standalone source files expose `pub fn evaluate(x:i64)->i64`. Provide 1–16 distinct integer inputs and exact expected outputs, one of which is the measured input. This measures only that input, not all inputs; the candidate is not proved universally equivalent. Wrong output aborts before timing.

## Prepare a dedicated reviewed release library bundle

The explicit tested runtime is Linux x86_64 Rust 1.99.1 (58cf8f9c3), Criterion 0.7.0 with default features disabled and `cargo_bench_support`. A fixed illustrative package and lock in `examples/criterion-bundle` records the dependency selection. Prepare third-party artifacts separately, under your own review, before authorizing a benchmark. The local test reused precompiled release libraries with matching registry checksums; it did not build the dependency tree inside the restricted sandbox. The following is the preparation recipe rather than an independently validated installer:

```sh
cd examples/criterion-bundle
cargo +1.99.1 fetch --locked
cargo +1.99.1 build --release --locked --offline
cd ../..
```

Create a new dedicated directory containing only one regular `lib<crate>-<16 hex digits>.rlib` for each of the following crates; also include matching `libserde_derive-*.so` and `libzerocopy_derive-*.so` if the zerocopy metadata references it. No unrelated private crate, executable, Cargo config or credentials. The local tested bundle held 32 files, about 63 MiB.

```
criterion serde_json oorandom itertools anes num_traits clap serde
tinytemplate ciborium regex cast criterion_plot walkdir same_file either
regex_automata regex_syntax ciborium_ll ciborium_io serde_core half cfg_if
zerocopy zmij itoa memchr clap_builder clap_lex anstyle
```

```sh
python3 -B -c 'from pathlib import Path; from glimmer_core.runtime_bundle import tree_digest; import sys; print(tree_digest(Path(sys.argv[1])))' /absolute/path/to/criterion-libraries
./glimmer criterion-qa --runtime /absolute/path/to/criterion-libraries \
  --runtime-tree-sha256 YOUR_REVIEWED_SHA \
  --rust-toolchain /absolute/path/to/1.99.1-x86_64-unknown-linux-gnu \
  --confirm-execution < benchmark.json
```
If no system linker is available, pass an explicit trusted Zig distribution with `--zig-toolchain`. Compilation is isolated with the pinned library/toolchain trees read-only; only the checked ELF is mounted for execution. The benchmark writes Criterion JSON in an initially empty temporary directory, validates the exact sample count and recomputes median/mean from raw measurements. Network, private home, GPU and host fallback are unavailable. The integration does not distribute Criterion's MIT/Apache-2.0 code/binaries.
