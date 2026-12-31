# ProofGate: bounded regression evidence / evidencia de regresión

The original eight-state Rust gate is preserved: it admits only when all eight conditions are verified. The portable profile checks explicitly supplied single-file Python or Rust console code against an independently supplied contract and a deliberately different mutant. It runs the positive program, the mutant, and the positive program with reversed input order in the existing offline sandbox. The mutant must complete successfully and give a wrong answer to at least one test. A compilation failure, a crash or a timeout is not evidence that the mutant was detected.

Build the trusted solver from source (see README):

```sh
rustc --edition=2024 -F unsafe-code -O rust/main.rs -o constraints-solver
rustc --edition=2024 -F unsafe-code --test rust/main.rs -o constraints-tests
./constraints-tests
```

Create a JSON request, for example:

```json
{"source":"print(int(input())*2)","mutant":"print(int(input())*3)","contract":{"language":"python","cases":[{"stdin":"3\n","expected_stdout":"6\n"},{"stdin":"5\n","expected_stdout":"10\n"}]}}
```

```sh
./glimmer proof-qa preview --solver /absolute/trusted/constraints-solver < request.json
./glimmer proof-qa run --solver /absolute/trusted/constraints-solver --expected-binding REVIEWED_SHA256 --confirm-execution < request.json
```

Preview does not run the submitted code. Review and copy the exact binding SHA from preview. For Rust use `--rust-toolchain /absolute/trusted/toolchain` in both calls; the profile requires a trusted system C linker (`cc`). A cold Zig linking attempt timed out at the existing 10s compilation cap, so Zig is not exposed by this profile. The selected executable fingerprints are sampled before/after; this does not attest all dynamic libraries or the machine. Require 2–4 distinct stdin tests and a timeout of at most 5 seconds each. It does not accept a precomputed proof receipt from the model. The independent Python decision must agree with the original Rust gate. Nothing is installed in production.

En español: se verifica el código correcto, se comprueba que una versión defectuosa realmente falla por su resultado (no porque se bloquee), se repiten las pruebas con entradas en otro orden y se comparan las huellas. Solo ocho condiciones verificadas permiten el resultado positivo. Es evidencia acotada de una regla, no una certificación de que un programa entero es infalible ni de que funciona una interfaz gráfica.
