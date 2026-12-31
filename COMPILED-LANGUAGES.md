# C, C++ and Rust linked laboratory extension (RC14)

No compiler is bundled, downloaded, installed or auto-discovered in user directories. The existing system gcc/g++ path is unchanged. For Linux where system development tools are absent, this candidate adds an **explicit trusted Zig release directory** as a self-contained frontend. The exact genuine installed directory must have the official release naming shape `zig-<host-arch>-linux-<version>`, executable `zig`, and the expected lib/std, lib/libc and lib/libcxx trees. Do not select a whole home, arbitrary executable or untrusted package. The operator is responsible for verifying upstream artifact integrity and license separately.

| Mode | System compiler path | Explicit Zig path | Evidence on candidate host |
|---|---|---|---|
| C compile/test | gcc | fixed zig cc | actual 2/2 user cases, compiler error rejected |
| C++ object compile | g++ | fixed zig c++ | actual successful object/invalid type rejected |
| C++ linked test | g++ | refused | system g++ absent; Zig cold timed out at 10 and 20s |
| Rust metadata compile | rustc | not needed | original actual verified |
| Rust linked test | trusted Rust + system cc/gcc | trusted Rust + fixed Zig linker shim | actual input 3 → output 6, 14.686s link with explicit 20s cap |

The system compiler interfaces are conditional on the installed compiler/linker and matching development libraries. This host had no gcc/g++/cc/clang or standard linker driver; system C/C++ linked tests are not claimed verified. Cold linked C++ with Zig is deliberately refused instead of raising safety limits or pretending it passed.

Example using explicit paths to already installed genuine toolchains:

```sh
printf '%s\n' '{"language":"c","source":"#include <stdio.h>\\nint main(void){ puts(\\"fictional\\"); return 0; }","mode":"test","cases":[{"stdin":"","expected_stdout":"fictional\\n"}]}' |
 python3 -m glimmer_core.qa_cli run --zig-toolchain /exact/installed/zig-x86_64-linux-VERSION

printf '%s\n' '{"language":"rust","source":"fn main(){println!(\\"fictional\\");}","mode":"test","cases":[{"stdin":"","expected_stdout":"fictional\\n"}]}' |
 python3 -m glimmer_core.qa_cli run --rust-toolchain /exact/installed/rust-toolchain --zig-toolchain /exact/installed/zig-x86_64-linux-VERSION --compile-seconds 20
```

The same `--zig-toolchain` / `--rust-toolchain` / `--compile-seconds` options are available in [guided programming](GUIDED-CODE.md), purely from the operator, never from model output. In guided mode explicit `--approve-qa`, enabled guide and independent hidden user oracle remain mandatory. The chosen compiler location is not supplied to the model. The monotonic workflow reserves the additional compiler wall time before QA starts.

All compilation arguments are fixed per language and selected standard. Rust with Zig uses a fixed local Python shim to forward rustc's linker invocation to `zig cc` inside the sandbox; no shell or user-defined flags. Compiler tree mounts are read-only and the preflight checks their read-only state. Zig caches are inside private sandbox tmpfs and are never reused from real HOME. A fixed one-core child affinity for Zig avoids internal thread pool exhaustion under the unchanged existing TasksMax32 and CPU100% caps. The compiler wall cap remains 10 seconds by default and can be explicitly selected up to 20 seconds; **CPU RLIMIT20/25, memory 768MiB, 0 swap, task limit, file limits, namespaces and no-fallback policy are unchanged**. Timeout is failure, no automatic alternate compiler or relaxed sandbox. A cold toolchain may still exceed the cap, especially with larger source.

Optional reproducible real tests (only run when resources are available):

```sh
GLIMMER_COMPILED_REAL_QA=1 GLIMMER_QA_ZIG_TOOLCHAIN=/exact/installed/zig-x86_64-linux-VERSION \
 GLIMMER_QA_RUST_TOOLCHAIN=/exact/installed/rust-toolchain \
 python3 -m unittest discover -s tests -p test_compiled_languages.py -v
```

The candidate's direct isolated C/C++/Rust fixtures ran using existing Zig 0.17.1 and Rust 1.101.0, with no GPU; tests of model-guided permissions/oracle transport used scripted models. In a separate real compatible CUDA DFlash2 session, C generated source passed four independent hidden cases after one invalid-format proposal was corrected, and linked Rust passed three independent hidden cases on the first proposal. No broad compiler compatibility or model mastery is inferred. The real opt-in suite can be rerun independently on the final candidate; the added preflight read-only assertions and conservative C++ denial are stricter than the directly tested initial frontend. No private project, source, toolchain or persistent cache is distributed.

## Español
Se amplía el laboratorio con C compilado y probado de verdad, C++ compilado y con error de tipos detectado, y Rust enlazado y ejecutado en una prueba real. Los compiladores deben existir ya; se elige expresamente la carpeta genuina de Zig y, para Rust, su herramienta correspondiente. No se monta el HOME ni se reutilizan cachés privadas. El compilador C++ enlazado de Zig agotó incluso el límite de 20 segundos: se rechaza esa ruta, sin cambiar las protecciones. Se mantienen los límites de CPU/memoria/procesos; los 20 segundos de compilación son opt-in y el valor normal sigue en 10. Los tests del usuario siguen siendo independientes, ocultos al modelo y sujetos a autorización explícita.
