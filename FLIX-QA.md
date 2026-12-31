# Flix QA / Pruebas Flix

The native Flix operation is available for a standalone source and
independently authored equality assertions. Tested with Flix 0.82.3 and
Temurin JDK 25.0.5.1+2. No compiler, JDK, or third-party files are shipped.
Use trusted distributions from [Flix](https://flix.dev/) and
[Adoptium](https://adoptium.net/). Prepare a dedicated directory containing
jdk/bin/java (with its standard JDK runtime) and flix.jar. Preserve all
licenses. The existing bundle limit is 512 MiB and rejects symlinks; if
the supplied JDK has internal license-file symlinks, a local independent
copy can materialize only verified in-tree regular file targets without
altering the original. Never copy an external link target or unrelated
personal files. Obtain the exact tree digest using the existing
[approved bundle fingerprint mechanism](SKILLS.md).

Example (set VERIFIED_TREE_SHA to the independently verified digest):
```sh
glimmer flix-qa --runtime /absolute/path/to/flix-runtime --runtime-tree-sha256 "$VERIFIED_TREE_SHA" --confirm-execution <<'JSON'
{"source":"def double(x: Int32): Int32 = x * 2\n","mode":"test","cases":[{"expected":"6","actual":"double(3)"},{"expected":"0","actual":"double(0)"}]}
JSON
```

For check-only use mode check and no cases. Test mode takes 1–16 distinct
pairs of single-line expected/actual expressions; a separate test source is
generated. This standalone profile rejects source annotations, external
imports and unsafe keywords (conservatively including comments/strings).
It uses an explicit minimal manifest with no dependencies and
`--no-install` inside the offline sandbox, even if Flix prints generic
dependency-resolution messages. No automatic init/sample test can count
as success. JVM heap is capped at 512 MiB, two processors, existing
scope/cgroup/file limits unchanged. Check or test runs in a disposable
project with fixed commands and no arbitrary flags. The result requires
clean exit, complete output, exact count and names of successful tests, and
zero failed/skipped. Source, generated tests, manifest and runtime are
revalidated. No network, external packages, GPU, host fallback or formal
proof of all program behavior is implied.

En castellano: permite comprobar tipos y ejecutar pruebas de igualdad reales
de un módulo Flix autónomo. Las pruebas se aportan aparte del código; no
cuenta una prueba de ejemplo, cero pruebas, ni resultados omitidos.
