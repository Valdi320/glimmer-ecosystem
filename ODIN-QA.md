# Odin native QA / Comprobación nativa de Odin

The fixed command builds a standalone Odin file inside an offline compiler
sandbox and compares complete stdout from a separate read-only ELF run.
It requires independently installed, reviewed [Odin](https://github.com/odin-lang/Odin/releases/tag/dev-2026-12)
and Clang/linker support, not a package manager or external dependencies.
The tested local Odin nightly was 2026-12-01 and used the Clang 23.1 toolchain
included with a separately installed [Lean release](https://github.com/leanprover/lean4/releases).
No compiler binaries, libraries or existing personal configuration are published.

Use **dedicated** roots with real regular files and no symlinks; each root is
limited to 4096 files and 512 MiB. The native Odin tree contains its core
libraries. For the tested Clang layout, make a new minimal directory from
the independently obtained, reviewed toolchain rather than mount the full
Lean installation. The tested set was:

- `bin/clang`, `bin/ld.lld`
- `lib/libclang-cpp.so.23.1`, `lib/libLLVM.so.23.1`, `lib/libc++.so.1`,
  `lib/libc++abi.so.1`, `lib/libunwind.so.1`, `lib/libz.so.1`,
  `lib/libatomic.so.1`, `lib/libgcc_s.so.1`, `lib/libgcc_s.so`
- `lib/crt1.o`, `lib/Scrt1.o`, `lib/crti.o`, `lib/crtn.o`
- Regular files under `lib/clang` and `lib/glibc`, preserving directory layout.

Resolve any listed filename aliases only if they lead to regular files inside
the reviewed original toolchain. Copy those bytes under the listed relative
names; do not copy symlinks or unrelated contents. Verify the copied toolchain
by inspecting its files and comparing their SHA-256 hashes to the approved
source. The tested minimal bundle contained 28 regular files, about 151 MiB.
Other distributions and toolchain versions may need a different set; they have
not been validated.

From the portable toolkit root, after reviewing both roots, compute the
same tree fingerprints used by the adapter:

```sh
python3 -c 'from pathlib import Path; from glimmer_core.runtime_bundle import tree_digest; import sys; print(tree_digest(Path(sys.argv[1])))' /absolute/path/to/odin-bundle
python3 -c 'from pathlib import Path; from glimmer_core.runtime_bundle import tree_digest; import sys; print(tree_digest(Path(sys.argv[1])))' /absolute/path/to/clang-bundle
```

Record the two reviewed digests for repeated executions:

```sh
printf '%s\n' '{"source":"package main\nimport \"core:fmt\"\nmain :: proc() { fmt.println(\"ODIN_RESULT\", 6 * 7) }","expected_stdout":"ODIN_RESULT 42\n"}' |
  ./glimmer odin-qa --odin /absolute/path/to/odin-bundle --odin-sha ODIN_TREE_SHA256 \
  --clang /absolute/path/to/clang-bundle --clang-sha CLANG_TREE_SHA256
```

Exit 0 means the supplied oracle matched; 3 means the check failed; 2 means
refusal or infrastructure failure. The compiler and linker are mounted
read-only and excluded from the run phase; only the checked ELF is executed.
No network, no package manager, no generic host fallback, no access to the
user's actual project. The tool does not prove complete program correctness.

En español: se necesitan dos directorios dedicados, el compilador Odin y su
enlazador Clang revisados. La comprobación compila el código en un entorno
aislado y compara exactamente el resultado. Un resultado incorrecto o un
error de compilación no pasan la prueba.
