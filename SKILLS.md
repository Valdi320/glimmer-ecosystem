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
