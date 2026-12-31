# Koka QA / Pruebas Koka

The native Koka operation is available for a standalone source using its
implicit standard prelude and system GCC. Tested with Koka 3.2.9 and a separate
pinned LLVM lld executable. The existing offline sandbox and runtime bundle
limits apply, including the 8 MiB final artifact cap. No binaries are shipped.
Install Koka and lld separately from trusted releases of
[Koka](https://github.com/koka-lang/koka) and [LLVM](https://llvm.org/).
Select separate dedicated runtime directories, not your home or project
directory. Koka needs bin/koka, share/koka and lib/koka; linker needs bin/ld.lld.
Both complete trees must be pinned by the existing [bundle fingerprint
mechanism](SKILLS.md). Do not put unrelated files in these directories.

Example: replace the paths and set both digest variables to the independently
verified lowercase SHA-256 values.

```sh
glimmer koka-qa --koka /absolute/path/to/koka-runtime --koka-sha "$KOKA_SHA" \
  --linker /absolute/path/to/lld-runtime --linker-sha "$LINKER_SHA" \
  --confirm-execution <<'JSON'
{"source":"fun main()\n  println(3 + 4)\n","mode":"test","expected_stdout":"7\n"}
JSON
```

For compile-only, mode check and expected_stdout null. No user-specified
compiler flags or external imports/FFI are allowed in this narrow profile.
It builds once with one job, optimization and no debug output, using the
explicit system GCC and dedicated lld. This controls the large intermediate
runtime objects without raising resource limits. A bounded verified native
ELF artifact is the only program mounted in a separate read-only execution
sandbox, with no compiler or source directory. Compile diagnostics, including
observed Koka standard-library/GCC warnings, remain visible in the receipt.
The execution output must match the separate expected value exactly; invalid
types and incorrect values do not pass. Source, artifact and pinned tool
trees are revalidated. No network, GPU, external packages or host fallback.
This is a finite test, not a proof of every program behavior or its effects.

En castellano: permite compilar Koka de verdad y probar el ejecutable
resultante en un segundo entorno aislado. Comprueba exactamente el resultado
que se esperaba; no descarga dependencias ni modifica el sistema. Los avisos
del compilador se conservan.
