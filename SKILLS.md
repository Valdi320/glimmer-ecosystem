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
mounts. The complete regular-file tree is bounded at 4,096 files and 512 MiB and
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

Verified with both actual [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28)
and [Blood 0.0.30](https://github.com/anomalyco/blood/releases/tag/v0.0.30)
compilers and their separate complete local standard library bundles: `check --offline` and
`test --offline --engine vm --trials 8`, exact complete smoke output, and a
deliberately incorrect test was rejected. The compiler and standard library
are not bundled in Glimmer. The operator supplies legitimate upstream files.

## Compiled ELF artifact operations (RC65)

A project operation may additionally declare exactly
`"artifact":{"kind":"elf","path":"program"}`. The build step gets a private
writable temporary project; the selected compiler/runtime bundle stays
read-only. A successful build must create the specified regular executable
ELF with a bounded size. The host checks input/template bytes and the artifact
digest, then runs the ELF directly in a fresh read-only isolated workspace,
without shell, Python/Node launch shim, compiler bundle or original project.
The build diagnostic is separate from the exact program output; a failed
build never starts the artifact. Execution cannot replace project files.
No general postprocessor is enabled.

Structured fixed path tokens permit reviewed compiler arguments such as:
```json
{"kind":"artifact","path":null,"prefix":"","suffix":""}
{"kind":"bundle","path":"library/core/src/lib.rt","prefix":"core=","suffix":""}
{"kind":"input","path":null,"prefix":"example=","suffix":",core,std"}
```
Only an existing file in the pinned separate bundle, the template input or
the declared output file is substituted. Prefix/suffix have a narrow ASCII
token grammar. No user/model-provided arbitrary paths or argument strings
are accepted at execution time. Bundle metadata cache is process-local and
the entire tree is re-enumerated; any changed identity invalidates the cached
digest. All symlinks are refused; if a legitimate upstream bundle uses
internal symlinks, prepare a dedicated dereferenced copy only after verifying
every target is a regular file within that exact upstream bundle.

Actual [Rattle](https://github.com/anthropics/rattle) Rust-dialect and native
Rattle fixtures compiled and ran with independent exact stdout, and a
deliberate arithmetic mutant failed. These were explicit experimental
`--unproved` builds, whose compiler diagnostic says no theorem covers the
artifact. A smoke/output test is **not** formal proof or universal correctness.
The engine, libraries and any compiler-specific toolchain remain separately
installed by the owner.

## Fixed headless run script (RC68)

For an ELF-producing project operation the owner can explicitly set
`"artifact":{"kind":"elf","path":"program","run_script":"play.txt"}`.
The named file must already be a fixed .txt entry in the reviewed project
template, not the input source or an arbitrary host path. The artifact is
then invoked directly as `/opt/benchmark-program --run /work/play.txt`.
The run phase receives a read-only copy of that exact script, not the source
or compiler bundle. No shell, generic postprocessor or caller-selected run
arguments are supported. Output is still subject to the complete smoke
oracle and the same resource/time limits.

A real [FangEngine/Rattlib](https://github.com/Amir-BK/FangEngine/tree/1475510e41b26208e5d5d535b9d9da5300956a1b)
scene was compiled with the separately installed Rattle toolchain and tested
with 120 quiet frames and 156 movement frames. See the optional
[real test](tests/test_skill_run_script_real.py) for the manifest, toolchain
paths relative to its pinned bundle and exact checked output. Correct movement
collected one coin at x=210; the mutant without the single-collection guard
collected 41, reported an invariant failure and exited 1. This was an
explicitly unproved compilation and is not formal verification, visual
quality certification, or proof of a whole game. No third-party code or
binary is bundled here.

See [optional guide-only tool workflows](TOOL-GUIDES.md) for five separately reviewed and manually enabled reference manifests.
