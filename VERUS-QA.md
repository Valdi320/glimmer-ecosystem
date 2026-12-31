# Verus standalone proof QA (RC90)

This fixed profile uses the real Verus 0.2026.12.20.7c69201 verifier with Z3 4.16.0 and the matching Rust 1.100.1 toolchain. Each independent caller-specified proposition becomes an unconditional proof function within the trusted `verus!` block. Verus runs with `--no-cheating`, one thread, a bounded SMT resource limit and whole-crate verification. Its JSON must identify the exact requested proof functions, show nonzero verified obligations, zero errors and no failed notes. A zero-obligation successful return is not accepted. The caller must state the right property; this does not prove unrelated application behavior, nor remove the verifier's trusted mathematical library assumptions.

```json
{"source":"spec fn twice(x:int) -> int { x+x }","proofs":[{"parameters":[{"name":"x","type":"int"}],"statement":"twice(x)==2*x","body":""},{"parameters":[{"name":"x","type":"nat"}],"statement":"x+1>x","body":""}]}
```

Supply 1–4 distinct propositions, each with 0–4 separately named parameters of type `int`, `nat` or `bool`. The source is an optional simple ASCII Verus specification/lemma fragment. The generated proof body may be empty (SMT can discharge many simple obligations), or contain bounded proof statements. Explicit preconditions, assumptions/admissions, external bodies, attributes, unsafe constructs, source imports and custom macros are outside this first restricted profile. The native `--no-cheating` flag remains enabled regardless of input. The test corpus includes a false postcondition, a mutated definition, and an attempted assumption. No executable is produced or run.

Use a separately reviewed unmodified official Verus distribution matching version `0.2026.12.20.7c69201` commit `7c69201dc9760da87be2306d74fc2f281a4fbf50` (Linux x86_64). The tested official local distribution is about 151 MiB and contains only the ten regular files:

```
cargo-verus
libverus_builtin_macros.so
libverus_builtin.rlib
libverus_state_machines_macros.so
libvstd.rlib
rust_verify
version.json
verus
vstd.vir
z3
```

The exact tested Rust version is `rustc 1.100.1 (20ddd0171 2026-11-25)`. Use its explicitly installed recognized toolchain directory; no Rustup home/config, Cargo credentials or other project is mounted. The verifier is invoked directly as `rust_verify`, with the pinned Z3 path and explicit sysroot, so the wrapper never downloads or changes the compiler.

```sh
python3 -B -c 'from pathlib import Path; from glimmer_core.runtime_bundle import tree_digest; import sys; print(tree_digest(Path(sys.argv[1])))' /absolute/path/to/verus-x86-linux
./glimmer verus-qa --runtime /absolute/path/to/verus-x86-linux \
  --runtime-tree-sha256 YOUR_REVIEWED_SHA \
  --rust-toolchain /absolute/path/to/1.100.1-x86_64-unknown-linux-gnu \
  --confirm-execution < proof.json
```

All proof checks run inside the unchanged bounded offline sandbox; no GPU, host fallback, package download or model-private workspace. Third-party binaries are not included in this repository.
