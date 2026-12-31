# Custom skills / habilidades propias

An operator can register their own reference guide or a narrowly defined, separately installed tool in a dedicated private registry. The manifest describes its purpose, source links, aliases and optional runtime. Nothing is downloaded or installed; source links are reference metadata only. A preview binds the exact manifest to the registry and executable hash. Adoption requires that reviewed approval and every declared smoke test must match **exact output**, not merely a substring.

Example manifest (replace the SHA with the exact digest of your trusted separately installed executable):

```json
{"id":"numeric-sort","name":"Numeric sort","version":"system","aliases":["sort numbers"],"purpose":"Sort numeric text","guide":"Reference: sort a supplied file as numbers.","sources":["https://www.gnu.org/software/coreutils/"],"runtime":{"executable":"/usr/bin/sort","sha256":"REPLACE_WITH_EXACT_SHA256","operations":{"sort-numeric":{"argv":["-n","{input}"],"extension":".txt","description":"Sort numbers","smoke_input":"2\n1\n","smoke_output":"1\n2\n"}}}}
```

```sh
sha256sum /usr/bin/sort
./glimmer skills init --registry /absolute/private/new-registry
./glimmer skills preview --registry /absolute/private/new-registry < manifest.json
./glimmer skills adopt --registry /absolute/private/new-registry --approve REVIEWED_PREVIEW_SHA --confirm < manifest.json
./glimmer skills list --registry /absolute/private/new-registry
printf '15\n-3\n7\n' | ./glimmer skills run --registry /absolute/private/new-registry --id numeric-sort --operation sort-numeric --expected-manifest-sha MANIFEST_SHA_FROM_ADOPTION --confirm
```

A guide-only manifest has `"runtime":null` and cannot execute. The operator chooses the exact ID and operation, never the model. Runtime arguments are fixed path-free tokens; flat operations require exactly one input placeholder. Explicit project operations may also use the project root and zero input placeholders. The separately trusted executable is mounted read-only in the existing offline CPU sandbox, with no private HOME or GPU. Generic shells/interpreters, external path arguments, unreviewed operations, postprocessors and automatic dependency installation are excluded. Results are untrusted tool output; a passing smoke test is not a universal correctness guarantee. Any changed executable requires a new reviewed skill/version, never silent repair or overwrite.

En español: se registra una herramienta ya instalada, se revisan sus operaciones exactas y se comprueba que funciona antes de adoptarla. El modelo no obtiene permiso para inventar comandos ni instalar software por su cuenta. Una guía sin ejecutable sigue siendo solo una referencia.

## Guided selection / Selección guiada

`skill-guided` separates the decision from execution. Pass a JSON object with
`objective`, `source`, and `allowed` (1–8 objects containing `id`, `operation`,
and `manifest_sha256` from previously adopted skills). All three phases take the
same JSON through stdin.

1. `python3 -m glimmer_core skill-guided preview --registry REGISTRY < request.json`
2. Review the returned operation list and input fingerprint. With the explicit
   preview digest and a user-started local model, run
   `skill-guided select --registry REGISTRY --approve DIGEST --endpoint http://127.0.0.1:8080 --model local --confirm-local-disclosure`.
3. Review the selected operation. To execute it, use
   `skill-guided run --registry REGISTRY --approve DIGEST --choice INDEX --approve-selection SELECTION_DIGEST --confirm`.

The model receives the objective and limited operation descriptions, not the
source, executable path, arguments or full guide. It may return no match. The
owner confirms the exact selection before execution. Changing the source,
registry, manifest, executable or selection invalidates the relevant approval.
Output is actual isolated process output, not a model claim or guarantee of
correctness. No automatic download, arbitrary tool arguments or production edits.

## Project templates and full pinned runtime bundles (RC64)

Some compilers require adjacent standard-library resources, not just a single
binary. A runtime may now include an additional `bundle` object:
`{"root":"/absolute/dedicated/runtime","entry":"compiler","tree_sha256":"REVIEWED_TREE_SHA256"}`.
The original executable path and executable SHA-256 are still mandatory,
and the entry must be that executable relative to the bundle root. Use a
dedicated trusted runtime directory, not your home or a project. No symlinks,
special files, automatic downloads, external dependencies or arbitrary
mounts. The complete regular-file tree is bounded at 128 files and 2 GiB and
is mounted read-only. Its digest is calculated by concatenating, in sorted
relative file-name order, each UTF-8 relative name, NUL byte, and binary
SHA-256 of that file, then taking SHA-256 of that sequence. A changed
compiler or bundle must be reviewed again.

A runtime operation may include:
```json
{"project":{"input_path":"main.blood","files":{"package.blood":"Package {\n name: \"portable_lab\"\n version: \"0.1.0\"\n entry: \"portable_lab.main\"\n}\n"}}}
```
Only safe bounded relative paths, up to 16 fixed template files with no
collision with the explicit input, and no path traversal are permitted.
All files are copied into a fresh read-only isolated project and checked
unchanged after the operation. Fixed argv may refer to `{input}` or the
exact project root `/work`, never an arbitrary external path.
No generic shell, arbitrary postprocessor or installer is enabled.

Verified with the actual [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28)
compiler and full local standard library bundle: `check --offline` and
`test --offline --engine vm --trials 8`, exact complete smoke output, and a
deliberately incorrect test was rejected. The compiler and standard library
are not bundled in Glimmer. The operator supplies legitimate upstream files.
