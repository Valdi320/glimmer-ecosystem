# Proptest property QA (RC86)

Instead of accepting a handful of handpicked answers, this command asks Proptest 1.9.0 to generate 256 deterministic cases from an explicit inclusive integer range. The candidate defines `pub fn evaluate(x: i64) -> i64`. A separately supplied arithmetic oracle is parsed and converted to Rust, not imported from the candidate. A failing case is shrunk by Proptest and reported with the minimal failing input. Successful receipts require exactly 256 cases, clean exit, no extra output and an unchanged executable fingerprint. This is bounded regression evidence, not proof for all possible inputs or a hostile-code attestation.

## Prepare a trusted local bundle

No third-party binaries or compiler are included. The verified Linux x86_64 profile uses Rust 1.99.1 (58cf8f9c3), Proptest 1.9.0 with default features disabled and `std`, plus its release library dependencies. The fixed example under `examples/proptest-bundle` supplies the dependency manifest and lock. Prepare dependencies as a separate, owner-reviewed installation step using Cargo's official registry, then compile with the matching compiler; compilation from scratch exceeds the existing sandbox's per-file cap on this machine. Do not execute user/model-provided source in that preparation step. The example is a reproducibility recipe; the real test here reused already built local release libraries with matching registry checksums. The vendor-all offline operation lacked a non-Linux crate, so the public runtime does not attempt dependency installation or fetching.

```sh
cd examples/proptest-bundle
cargo +1.99.1 fetch --locked
cargo +1.99.1 build --release --locked --offline
cd ../..
```

Select a **new dedicated directory** and copy only the exact, regular release libraries listed below (one artifact per name, no symlinks). The optional `libzerocopy_derive-*.so` is required if the selected zerocopy metadata references it. Do not copy project libraries, executables, Cargo configuration, credentials or other files.

```
proptest num_traits rand_chacha regex_syntax bitflags unarray rand
rand_xorshift rand_core ppv_lite86 getrandom cfg_if libc zerocopy
```

Files are named `lib<crate>-<16 hex digits>.rlib`. The library snapshot must contain exactly this set and optionally the one derive shared library; no other directories/files. Fingerprint this owner-selected directory with:

```sh
python3 -B -c 'from pathlib import Path; from glimmer_core.runtime_bundle import tree_digest; import sys; print(tree_digest(Path(sys.argv[1])))' /absolute/path/to/proptest-libraries
```

Example input:

```json
{"source":"pub fn evaluate(x:i64)->i64 {x*x+2}","expected":"x*x+2","minimum":-1000,"maximum":1000,"seed":42}
```

```sh
./glimmer proptest-qa --runtime /absolute/path/to/proptest-libraries \
  --runtime-tree-sha256 YOUR_REVIEWED_SHA \
  --rust-toolchain /absolute/path/to/1.99.1-x86_64-unknown-linux-gnu \
  --confirm-execution < property.json
```

When a system linker is unavailable, supply the existing explicitly installed Zig distribution with `--zig-toolchain /absolute/path/to/zig-x86_64-linux-0.17.1`. Seed 0–255; bounds -1,000,000 to +1,000,000; supported oracle operations: `x`, integers, addition/subtraction/multiplication, `abs`, `min`, `max`. Overflow is checked, not silently wrapped. This is a fixed single-function profile, not a general Cargo workspace or arbitrary property-language interface.

Compilation uses the existing offline sandbox and mounted read-only pinned library/compiler trees. Execution uses a separate empty workspace and mounts only the verified ELF. No private home, network, GPU, implicit installation or fallback outside the sandbox. Proptest has its own MIT/Apache-2.0 licensing; this repository only contains integration code and dependency metadata.
