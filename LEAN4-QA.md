# Lean 4 standalone axiom-free core QA (RC89)

Lean can report a successful exit for a theorem that uses `sorry` or an explicit axiom. This profile rejects known unsafe/omitted-proof constructs and, critically, emits `#print axioms` for every independently requested theorem. Success requires each exact named message "does not depend on any axioms", clean exit and no warnings or other output. The proof checker uses the actual Lean 4.37.1 kernel with trust level 0. This verifies the stated obligations in the restricted profile, not all behavior of arbitrary code.

## Examples

For natural-number regression equalities:
```json
{"source":"def double (n : Nat) : Nat := n+n","mode":"test","cases":[{"function":"double","arguments":[2],"expected":4},{"function":"double","arguments":[0],"expected":0}]}
```

For a separately specified general theorem:
```json
{"source":"","mode":"prove","cases":[{"statement":"∀ n : Nat, n + 0 = n","proof":"fun _n => rfl"}]}
```

Check mode uses nonempty `source` and no cases and verifies compilation only. Test mode accepts 1–16 distinct cases, 1–4 natural arguments 0–1000 and expected values 0–10000. Prove accepts 1–16 explicit propositions and their one-line proof expressions, checked separately from the source. User code is appended to the fixed trusted prefix `prelude; import Init.Data.Nat.Basic`. Input imports, directives, axioms, sorry/admit, unsafe/partial definitions and custom macros/elaboration are refused. General Mathlib, arbitrary module imports, code generation and run mode are not included. The profile intentionally rejects warnings, not just errors.

## Prepare a reviewed Linux x86_64 Nat-core runtime

No third-party compiler or libraries are distributed. Use the exact reviewed Lean 4.37.1 release, commit `6be762c4573d467cf3159beda61a8e74cc269a36`. The tested executable SHA-256 `d42bdbe506509e88ecadfef183c0df6f55ddb4dd0c7a9933cb224000c0688490`, shared implementation SHA-256 `56ded81cf7e8314eaa45126b793749b574a7dfe82f780b5412704a53faebce5e`. Copy the following regular files into a new dedicated directory preserving their relative paths:

- `bin/lean`, `LICENSE`, `LICENSES`
- `lib/lean/libInit_shared.so`, `libleanshared.so`, `libleanshared_1.so`, `libleanshared_2.so`, `libleanshared_3.so` in the same `lib/lean/` directory.
- `lib/lean/Init.olean` and `Init.olean.server`, and all `*.olean` and `*.olean.server` files recursively under `lib/lean/Init/`.
- The exact 14 compiler-internal private module fragments below (these are library metadata, not personal data):

```
Init/Coe.olean.private
Init/Core.olean.private
Init/Data/Nat/Basic.olean.private
Init/Data/NeZero.olean.private
Init/Data/Zero.olean.private
Init/Grind/Attr.olean.private
Init/Grind/Interactive.olean.private
Init/Grind/Tactics.olean.private
Init/Notation.olean.private
Init.olean.private
Init/Prelude.olean.private
Init/SimpLemmas.olean.private
Init/SizeOf.olean.private
Init/Tactics.olean.private
```
These are relative to `lib/lean/`. The tested bundle was 1378 files/about 372 MiB; the entire distribution is much larger and is not mounted. Do not copy personal files or follow external symlinks. Fingerprint the selected directory:
```sh
python3 -B -c 'from pathlib import Path; from glimmer_core.runtime_bundle import tree_digest; import sys; print(tree_digest(Path(sys.argv[1])))' /absolute/path/to/lean-nat-core
./glimmer lean4-qa --runtime /absolute/path/to/lean-nat-core --runtime-tree-sha256 YOUR_REVIEWED_SHA --confirm-execution < proof.json
```
No model access, package fetching, GPU, private home, external imports or fallback outside the existing offline sandbox. Proofs may fail if they require missing tactics or library modules; do not broaden resource limits or reinterpret a failed result as a proof.
