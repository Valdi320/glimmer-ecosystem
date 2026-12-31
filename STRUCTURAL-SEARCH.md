# Structural code search / Búsqueda estructural de código

Optional upstream [ast-grep](https://github.com/ast-grep/ast-grep) binary,
installed separately by the operator. Tested with v0.51.4. No automatic download.
The owner grants read access to a project scope using the existing permissions
command, then selects specific source files (up to 16, 256,000 bytes total).

Example request:

```json
{"paths":["main.rs"],"language":"rust","pattern":"println!($X)"}
```

```sh
python3 -m glimmer_core structural-search --registry REGISTRY --grant GRANT \
  --binary /absolute/path/to/ast-grep --expected-sha SHA256 \
  --confirm-trusted-runtime < request.json
```

Only selected files are copied into an offline read-only sandbox. The binary must
have the explicit reviewed SHA-256; source and grant are checked again after
search. The command verifies each reported byte range, displayed line/column,
and actual text against the source snapshot. It never writes to the project.
The result includes up to 20 matches; overflowing the execution output bound
fails closed rather than falsely reporting no matches. A zero result is an
observation for this pattern and selected files, not proof of global absence
or semantic correctness.

Supported AST languages tested: Rust, C, C++, C#, Go, TypeScript, JavaScript,
Python. Native parser syntax matters: for C, use `foo($X);` to find call
statements; `foo($X)` gave no matches in the tested C fixture. Comments and
unselected files do not become matches in the tested Rust fixture. No claims of
complete language coverage, runtime behavior or code correctness are made.
