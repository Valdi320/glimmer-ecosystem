# Idris 2 total type and equality QA (RC87)

The fixed Idris 2 0.8.0 / Chez 10.4.1 Linux x86_64 profile checks a standalone module with total functions and optional separate caller-authored natural-number equality cases. For each case, the independent harness generates a typed `Refl` witness, accepted by Idris only when the terms normalize to the same value. The compiler alone may return exit zero for unfinished holes. Therefore this profile additionally queries the real compiler's metavariables with `:metavars` and requires **No holes**, including in the imported candidate. This is scoped checkable evidence for the specified expressions, not a proof of all application behavior or soundness against hostile code.

Input example:
```json
{"source":"module Candidate\npublic export\ndouble : Nat -> Nat\ndouble n = n+n\n","mode":"test","cases":[{"function":"double","arguments":[2],"expected":4},{"function":"double","arguments":[0],"expected":0}]}
```
For a type/totality check alone choose `"mode":"check","cases":[]`. Tests use 1–16 distinct cases, 1–4 natural arguments each, values 0–1000 and expectation 0–10000. Candidate source must start with `module Candidate`, be ASCII, and expose functions via `public export`. Imports are restricted to a small pure base-library list. Directives, explicit holes, known unsafe proof primitives, partial declarations and external imports are refused. General dependent programs, external packages, code generation, runtime execution and arbitrary proof terms are outside this first port.

## Prepare a dedicated runtime

The runtime is not distributed with Glimmer. Use your trusted local Idris 2 installation and Chez 10.4.1. The tested layout is copied from the full Idris distribution `libexec` directory into `idris/`, including its compiled prelude/base packages, `bin/idris2_app/idris2.so`, and `libidris2_support.so`. Copy the matching Chez executable and its two boot files into `chez/chez`, `chez/petite.boot`, `chez/chez.boot`; retain the corresponding licenses. Use actual regular files, never symbolic links to other installation directories. The tested bundle was about 328 MiB. Its compiler SHA-256 was 1e459cb1e1db24f0a9bb188ac947eb7f3a7267dd1fb477e2ca614c6b0968a0ec; Chez binary SHA-256 4c9ace684e7556098e627b6ea3e7ca2266e6c37585dbb351d71a9d6d970e901f. Other builds must be independently reviewed and tested.

Fingerprint the dedicated directory using:
```sh
python3 -B -c 'from pathlib import Path; from glimmer_core.runtime_bundle import tree_digest; import sys; print(tree_digest(Path(sys.argv[1])))' /absolute/path/to/idris2-runtime
./glimmer idris2-qa --runtime /absolute/path/to/idris2-runtime --runtime-tree-sha256 YOUR_REVIEWED_SHA --confirm-execution < proof-case.json
```
The fixed Linux system loader and its native system libraries launch Chez directly, with explicit boot paths and an isolated Idris prefix, avoiding Homebrew's hard-coded interpreter. No original executable is modified. Both compiler phases remain inside the existing offline sandbox, with bounded CPU, RAM, time and writable temporary workspace. No package fetching, GPU, private home, host fallback or third-party binaries in this repository.
