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

A guide-only manifest has `"runtime":null` and cannot execute. The operator chooses the exact ID and operation, never the model. Runtime arguments are fixed path-free tokens and exactly one input placeholder. The separately trusted executable is mounted read-only in the existing offline CPU sandbox, with no private HOME or GPU. Generic shells/interpreters, external path arguments, unreviewed operations, postprocessors and automatic dependency installation are excluded. Results are untrusted tool output; a passing smoke test is not a universal correctness guarantee. Any changed executable requires a new reviewed skill/version, never silent repair or overwrite.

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
