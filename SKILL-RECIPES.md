# Ready-to-review tool recipes / Recetas de herramientas revisables

The portable toolkit includes fixed recipes for six independently installed
tools. They do not download, install, enable, or execute anything on generation.
Each recipe specifies the tested tool version, official source links,
arguments, synthetic input and the complete expected output. You select a
trustworthy executable and its reviewed SHA-256; a different executable
version may refuse the exact smoke check instead of being silently accepted.

```sh
./glimmer skill-recipes list
./glimmer skill-recipes manifest jq-json --executable /absolute/path/to/jq \
  --sha256 REVIEWED_BINARY_SHA256 > jq-manifest.json
```

The generated JSON is only a proposal. Review it, then use the existing
[skills preview and explicit adoption](SKILLS.md). Do not use the digest of
an untrusted download as proof of authenticity. A notice reports whether the
provided binary digest matches the one tested by this project. A different
digest is not proof of safety; review the new binary and version independently.

| Recipe | Fixed operations |
|---|---|
| cargo-mutants | Enumerate mutations and show diffs of a single Rust file (does not run Cargo tests) |
| difftastic | Compare two Rust versions supplied as conflict-marker text |
| jq-json | Normalize JSON with sorted keys |
| html-markdown | Convert HTML into Markdown offline |
| lua | Execute one bounded Lua source in the offline sandbox |
| rattle-guard | Audit weak contracts, unproved build targets, and example counteranswers |

The nine complete smoke outputs were checked with the actual tools. The
independent controls distinguished formatting-only changes from changed
arithmetic in Difftastic, refused malformed JSON and Lua, and distinguished
weak Rattle contracts from strengthened contracts. Cargo Mutants enumerated
five candidate mutations for the synthetic predicate; this is not evidence
that the tests kill any of them. Rattle Guard is an audit, not a proof of
a program. Adoption still requires explicit approval and a successful
complete smoke test in the environment where the user runs it.

En español: seis herramientas, nueve operaciones ya preparadas para revisar.
El usuario instala el ejecutable por su cuenta, verifica su huella y genera
el manifiesto; Glimmer no lo habilita hasta superar la prueba exacta y obtener
la aprobación correspondiente.
