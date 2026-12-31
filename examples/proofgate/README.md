# Does your test catch a bug? / ¿Tu prueba detecta un fallo?

No model, GPU, private data or network is necessary. Use Linux with a working
user-systemd sandbox, Bubblewrap, Python 3 and the trusted constraints solver,
built as described in [ProofGate](../../PROOF-QA.md). Rust is required to build
that solver from source, not for the small Python program.

Both examples use exactly the same program and mutant:

- Correct: double a number.
- Wrong: double everything except zero, which incorrectly yields one.

From the repository root, build the trusted solver if needed:

```sh
rustc --edition=2024 -F unsafe-code -O rust/main.rs -o constraints-solver
./glimmer proof-qa preview --solver "$PWD/constraints-solver" < examples/proofgate/without-zero.json
```

Review the printed fingerprints and copy the exact binding SHA-256. It depends
on your own environment. Then run the fixed example using that binding:

```sh
./glimmer proof-qa run --solver "$PWD/constraints-solver" --expected-binding REVIEWED_SHA256 --confirm-execution < examples/proofgate/without-zero.json
```

The expected result is `not_verified` (exit 3): the incorrect program survives
both tests. Repeat the two steps with `examples/proofgate/with-zero.json` and
the **new** reviewed binding. Expected result:
`bounded_regression_verified` (exit 0), one mutant mismatch, correct program
passes both original and reversed case order. The only difference is the extra
zero case. A crash or compilation failure does not count as a caught bug.

Observed on Bazzite with the existing isolated environment, RC66: 0.41s and
0.48s respectively for the run commands (excluding installation and solver
build). This is one measurement, not a speed guarantee. A clean Debian cloud
host lacked a working user-systemd manager and Rust compiler, so these demo
executions were not verified there; no sandbox fallback was used.

En español: el mismo programa incorrecto supera las dos primeras pruebas.
Glimmer rechaza la verificación. Al añadir una sola prueba con cero, detecta
el error y admite la evidencia de esa regla concreta. No es una demostración
de que el programa entero sea correcto. Revisa cada huella antes de ejecutar.
