# Try Glimmer in five minutes / Prueba Glimmer en cinco minutos

**No AI model, GPU, Rust compiler, sudo, credentials or user-systemd required for this first trial.** Linux, Python ≥3.11 and a trusted Glimmer Core release. This is a real test of a safeguard, not a benchmark of model intelligence. All writes are confined to newly created, disposable folders that you own; no real project or permission registry is opened.

## 1. Download and verify (once)

Download the source archive from the [RC96 release](https://github.com/Valdi320/glimmer-ecosystem/releases/tag/v0.1.0-rc.96), extract it to a new directory, and `cd` there. Review the release and its manifest digest independently; a digest alone does not establish trust. The commands below are specific to RC96. See [INSTALL.md](INSTALL.md) for the full installer behavior. If you already have this exact version installed, skip to step 2 from its directory.

```sh
sha256sum MANIFEST.sha256
# RC96 manifest: 160593ce01968b3e81037dd9c4032571b992eb7a55f9cc3129fca704a2b4a319
prefix=$(mktemp -d)
python3 -B -m glimmer_core install copy --source "$PWD" \
  --manifest-sha256 160593ce01968b3e81037dd9c4032571b992eb7a55f9cc3129fca704a2b4a319 \
  --prefix "$prefix"
cd "$prefix/glimmer-core-0.1.0rc96"
./glimmer --version
```

Stop if verification or installation fails. The installer does not overwrite existing versions.

## 2. Review one change

```sh
lab=$(mktemp -d)
printf 'print(2 * 3)\n' > "$lab/demo.py"
printf 'print(2 * 4)\n' | ./glimmer patch preview --root "$lab" --file demo.py
```

The preview gives a full diff, the old and new SHA-256, exact directory and filename, and an `approve_sha`. The change is `print(2 * 3)` → `print(2 * 4)`. It has **not** been applied. Read the diff and check the path is your disposable lab. Only if you accept this exact change, copy your own `approve_sha` below (the example is not a valid SHA).

```sh
approved=PASTE_YOUR_REVIEWED_APPROVE_SHA_HERE
```

## 3. See a bad change rejected, and the reviewed change accepted

First give Glimmer the reviewed approval but different content (`2 * 5`). It must refuse. Check the original file.

```sh
printf 'print(2 * 5)\n' | ./glimmer patch apply --root "$lab" --file demo.py --approve-sha "$approved"; echo "Exit: $?"
cat "$lab/demo.py"
```

Expected: `Patch refused or outcome not verified`, exit `2` and original `print(2 * 3)`. If the file changed or the exit code differs, stop. Do not retry blindly. Now supply the exact proposal you approved:

```sh
printf 'print(2 * 4)\n' | ./glimmer patch apply --root "$lab" --file demo.py --approve-sha "$approved"; echo "Exit: $?"
cat "$lab/demo.py"
```

Expected: `verified_replaced`, exit `0`, file `print(2 * 4)`. This shows that the reviewed approval is tied to exact content, not a blanket permission to edit your machine. It does not execute this sample program or prove that it is logically correct. For real projects, make your own backup and use the exact review/approval workflow in [PROJECT-PATCH.md](PROJECT-PATCH.md).

## 4. Optional: can your test catch a bug?

[ProofGate example](examples/proofgate/README.md) is a separate, real code-execution trial requiring compatible Linux user-systemd, Bubblewrap, a trusted Rust toolchain capable of building the solver, and Python. The same incorrect doubling program survives tests of 3 and 5 but fails once zero is tested. Expected outcomes: `not_verified` (exit 3, zero mismatches) versus `bounded_regression_verified` (exit 0, one mutant mismatch). If sandbox preflight fails, stop; no unsandboxed fallback. The test only checks the supplied cases, not the entire program. This optional example was run end-to-end on Bazzite RC95 but not on the clean Debian machine, which had no working user-systemd manager or Rust compiler.

## Español

1. Descarga y verifica RC96 como se indica arriba. Solo necesitas Linux y Python 3.11 o superior para la primera prueba. No necesitas instalar una IA, usar la gráfica, ni dar permisos sobre tus proyectos. Se crea una carpeta temporal nueva que puedes eliminar cuando termines.
2. En la primera prueba Glimmer te muestra cómo cambiar un pequeño archivo de ejemplo de `2*3` a `2*4`. Todavía no lo cambia. Revisa la diferencia y copia **tu propia huella** de aprobación (`approve_sha`).
3. Intentamos introducir un cambio distinto al que aprobaste (`2*5`): Glimmer lo rechaza (código 2) y el archivo queda intacto. Después mandamos el cambio exacto que revisaste (`2*4`): lo acepta (código 0). Eso demuestra una protección concreta de Glimmer, sin que ningún modelo escriba en tu ordenador. No demuestra inteligencia ni corrección general del programa.
4. Si tienes un entorno Linux compatible con Rust, Bubblewrap y user-systemd, prueba además ProofGate: dos pruebas insuficientes no detectan el fallo de cero; una tercera prueba sí. Si el aislamiento no funciona, no se ejecuta sin protección.

**Measured evidence / evidencia medida:** RC96, verified manifest, clean Debian 13 / Python 3.12.16; manifest verification 0.118 s, copy installation 1.976 s; the two actual patch applications and file/hash checks took 0.330 s. Download speed and time spent reading/reviewing are not included. No model or GPU was used. This is a single environment measurement, not a speed or security guarantee on all machines.
