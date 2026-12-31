# Native Zig QA / Comprobación nativa de Zig

This fixed command checks a standalone program using a separately installed,
reviewed [Zig release](https://ziglang.org/download/). Tested version:
[0.17.1](https://ziglang.org/documentation/0.17.1/) on x86_64 Linux.
It does not download the compiler, use the package manager, or mount a
user project.

Select the dedicated official release directory named for its architecture
and version, with `zig` plus its standard library tree. No symlinks are
accepted. The Zig-only fingerprint profile permits up to 24,000 regular
files, 4096 directories and 512 MiB; all other generic runtime trees retain
their existing 4096-file cap. The tested tree contained 19,520 regular files.
Verify the upstream release separately first, then compute the full tree
fingerprint from the reviewed local files:

```sh
python3 -c 'from pathlib import Path; from glimmer_core.runtime_bundle import tree_digest; import sys; print(tree_digest(Path(sys.argv[1]),profile="zig"))' /absolute/path/to/zig-x86_64-linux-0.17.1
```

Record that expected fingerprint and use it in the command:

```sh
printf '%s\n' '{"source":"pub fn main() void { @import(\"std\").debug.print(\"ZIG_RESULT {d}\\n\", .{6 * 7}); }","expected_output":"ZIG_RESULT 42\n"}' |
  ./glimmer zig-qa --zig /absolute/path/to/zig-x86_64-linux-0.17.1 --zig-sha REVIEWED_TREE_SHA256
```

The compiler uses ReleaseSafe with stripped debug symbols to remain under
the existing per-file sandbox limit, without disabling safety checks.
The debug-symbol build hit a file-size signal in the measured environment.
The stripped safe build passed without raising limits. Compilation occurs
in private temporary storage with a pinned read-only toolchain; the resulting
verified ELF runs alone in a fresh read-only sandbox. The comparison uses
complete combined stdout and stderr, as Zig debug output uses stderr.
Exit 0 means the supplied oracle matched; 3 means the check failed; 2 means
refusal or infrastructure failure. This does not certify universal
correctness or arbitrary dependencies.

En español: el compilador Zig usa una compilación segura sin símbolos de
depuración, verificando el árbol completo de la instalación. Después solo
ejecuta el ELF resultante en un entorno separado. Un resultado incorrecto
o código que no compila no superan la prueba.
