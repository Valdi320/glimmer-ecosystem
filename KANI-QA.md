# Kani bounded Rust model-checking (RC91)

Kani 0.68.0 with CBMC 6.11.0 examines the finite values of the specified Rust parameter types symbolically rather than relying on random tests. This profile builds 1–4 independent named harnesses, each with 1–4 parameters of type bool, u8/u16/u32 or i8/i16/i32, automatically generated with `kani::any()`. The caller states the unconditional property. Each harness runs separately with exact name matching, unwind 12, default safety/overflow/unwinding/reachability checks enabled and no arbitrary flags. Success requires an exact single-harness receipt, positive check count and the caller's own unique assertion with SUCCESS. Failed, unreachable or undetermined checks are conservatively not accepted. The fixed unwind bound is important: this is bounded verification, not a proof of every program or unbounded loop.

```json
{"source":"fn double(x:u8)->u16 {(x as u16)*2}","proofs":[{"parameters":[{"name":"x","type":"u8"}],"statement":"double(x)==(x as u16)+(x as u16)"},{"parameters":[{"name":"x","type":"u8"}],"statement":"double(x)%2==0"}]}
```

Source is a restricted standalone safe ASCII Rust fragment. No explicit assumptions, Kani stubs/directives, unsafe declarations, custom macros or dependencies; generated harnesses are supplied by the verifier. A false assertion, overflow or unwinding failure cannot be accepted as proof. Any unsupported construct, timeout or resource limit results in failure/unconfirmed, not a silent fallback. The profile does not compile an executable or run it on the host.

## Prepare a reviewed runtime

Use the trusted official Kani 0.68.0 Linux x86_64 distribution and exactly the associated nightly compiler, `nightly-2026-08-21-x86_64-unknown-linux-gnu` (`rustc 1.100.0-nightly (8925ea358 2026-08-20)`). The tested distribution has 120 regular files and about 485 MiB, including its CBMC 6.11.0 binary, kani-driver, kani-compiler, macro and prebuilt libraries. It fits the current pinned bundle cap. Do not copy the wider Cargo or Rustup state directory, user projects, credentials or other executable programs.

Fingerprint the dedicated Kani directory:
```sh
python3 -B -c 'from pathlib import Path; from glimmer_core.runtime_bundle import tree_digest; import sys; print(tree_digest(Path(sys.argv[1])))' /absolute/path/to/kani-0.68.0
./glimmer kani-qa --runtime /absolute/path/to/kani-0.68.0 \
  --runtime-tree-sha256 YOUR_REVIEWED_SHA \
  --rust-toolchain /absolute/path/to/nightly-2026-08-21-x86_64-unknown-linux-gnu \
  --confirm-execution < proof.json
```
The actual component is invoked directly as `kani-driver` with the explicit matching Rust tree, not via a wrapper that may install software. No third-party binaries are distributed. All verification runs in the established offline sandbox with no private home, network, GPU or host fallback. This does not certify production code automatically; state your intended property and decide how to use the result.
