# Experimental CPU QA: Bend 2 and Lobster
Port of the native fixed offline operations using the existing Linux QA
sandbox. Tested with Bend 2.0.41 and the local Lobster v2026.9 runtime;
these version-specific tools are experimental. Supply an independently
installed dedicated runtime directory, not your home or a project directory.
No tool binaries or dependencies are shipped here.

Use the same [runtime tree fingerprint mechanism](SKILLS.md) as other
adopted bundles: the caller chooses and verifies the exact bundle contents,
with no symlinks, at most 512 MiB and the existing file/directory limits.
Bend requires bin/bend and bend2/base.bend; Lobster requires bin/lobster
and its modules directory. Use official releases from
[Bend](https://github.com/bendlang/bend) and
[Lobster](https://github.com/aardappel/lobster).

Examples (replace path, set VERIFIED_TREE_SHA to the independently verified
tree digest):
```sh
glimmer experimental-qa --runtime /absolute/path/to/bend --runtime-tree-sha256 "$VERIFIED_TREE_SHA" --confirm-execution <<'JSON'
{"language":"bend2","source":"import Base\n\ndef main() -> U32:\n  (3 + 4 : U32)\n","mode":"test","expected_stdout":"7\n"}
JSON
```

```sh
glimmer experimental-qa --runtime /absolute/path/to/lobster --runtime-tree-sha256 "$VERIFIED_TREE_SHA" --confirm-execution <<'JSON'
{"language":"lobster","source":"print(3 + 4)\n","mode":"test","expected_stdout":"7\n"}
JSON
```

For check-only use mode check and expected_stdout null. In test mode the
fixed checker runs first; only if it passes is the fixed command executed
with exact output compared to the caller's independent expected value.
Bend is restricted to CPU-pure code with optional Base import, no parallel
GPU call marker or IO; Lobster runs its headless MIR backend without imports.
The lexical restrictions are intentionally narrow and may refuse some otherwise
valid sources. No commands/flags are supplied by the program author, no
network/GPU access, no host fallback and no public package action. Sandbox
limits and pinned source/runtime revalidation remain in place. Bend's ordinary
check banner is **not** treated as mathematical proof; the separate proof
kernel is not exercised. This is scoped CPU evidence, no graphics certification.

En castellano: permite comprobar y ejecutar ejemplos autónomos de Bend 2 y
Lobster en CPU sin red. Se valida la salida exacta que espera el usuario.
Detecta código incorrecto y errores de tipos; no prueba todo el programa ni
sus funciones gráficas.
