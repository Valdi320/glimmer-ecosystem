# Guided single-file programming (RC10)

This component combines the published language-guide registry, local text model adapter and explicit source QA laboratory. It requests a single self-contained source proposal using an exact previously enabled guide. It does not open or modify projects, install dependencies, run packages, call tools from the model, store prompts or start a model automatically. Only the operator's separate explicit QA authorization allows isolated compilation/runtime checks.

Enable a guide first as documented in [LANGUAGES.md](LANGUAGES.md), and review its exact SHA-256 from the enable/show output. Choose a trusted running local compatible API as in [CHAT.md](CHAT.md).

## Draft without execution

```sh
printf '%s\n' '{"objective":"Write a self-contained Python function that doubles an integer."}' |
 python3 -m glimmer_core.guided_code \
 --registry "$HOME/glimmer-language-guides" --guide python --guide-sha256 YOUR_REVIEWED_GUIDE_SHA \
 --endpoint http://127.0.0.1:8080 --model local
```

This returns an **unverified draft**, even if the model's explanation sounds confident. It does not execute the source or perform automatic tests. The guide and objective are supplied to the selected local model; do not use confidential prompts with an endpoint you do not trust.

## Separately authorize the sandbox and give an independent user oracle

```sh
printf '%s\n' '{"objective":"Read an integer and print twice its value.","cases":[{"stdin":"3\n","expected_stdout":"6\n"},{"stdin":"5\n","expected_stdout":"10\n"}]}' |
 python3 -m glimmer_core.guided_code \
 --registry "$HOME/glimmer-language-guides" --guide python --guide-sha256 YOUR_REVIEWED_GUIDE_SHA \
 --endpoint http://127.0.0.1:8080 --model local \
 --qa-mode test --approve-qa --repairs 1
```

`--approve-qa` explicitly authorizes bounded laboratory checks of generated source for this one request, including the selected maximum repairs; never supply it unless you are authorizing that execution. Otherwise choose a draft, inspect the returned source, and use the explicit QA command from [QA.md](QA.md) separately. The model cannot grant this approval. Supported test mode requires 1–4 explicit independently supplied cases with expected output; the model cannot create, replace or see the oracle, including inputs and expected outputs. Runtime output is also withheld from repair prompts; the model gets only failing case numbers or a bounded compiler diagnostic where safe. The host checks both the QA receipt's source hash and actual step output against the original exact expected combined stdout/stderr. A model-generated test or claim is never accepted as independent evidence. Matching these cases is a limited result, not a proof of general correctness.

Use `--qa-mode compile --approve-qa` for Python syntax checking, C/C++ object compilation or Rust metadata compilation with an explicitly chosen trusted `--rust-toolchain /exact/installed/toolchain`. Python, C, Rust, JavaScript, native TypeScript and Go can run independent user-case tests when the required compiler/linker exists; C++ linked tests require system g++ and are not verified on this host. Optional explicit `--zig-toolchain` supports C compile/test, C++ compile only and Rust linking via a fixed local shim (see [COMPILED-LANGUAGES.md](COMPILED-LANGUAGES.md)). Rust still requires an explicit Rust toolchain. Compilation does not prove behavior, and cases are refused in compile mode. Other bundled guides remain draft-only. No runtime is bundled or installed.

## Repair and failure rules

The model must return exact JSON language/source/explanation fields. Extra fields, fabricated tests, changed language, malformed JSON, known sensitive patterns and duplicate unchanged source are refused. The local adapter refuses model tool calls. The operator can authorize 0–2 corrections (default 0); each correction counts against that budget. A malformed proposal may be corrected, or a known compile diagnostic or user oracle mismatch may be supplied. A sandbox/ambiguous infrastructure failure, timeout/truncated output or insufficient remaining deadline stops rather than retrying outside the approved boundary. The original user oracle is kept unchanged throughout. The guide digest and enabled status are checked before/after model calls and after QA; disabling a guide prevents continued processing. This is not a hard kill of a currently running operator-approved sandbox invocation.

Result status:
- `unverified_draft`: source proposal only, no execution; unverified model explanation.
- `compile_only_pass`: isolated compilation succeeded; no behavioral tests were run.
- `user_cases_pass`: actual receipt and exact outputs matched the independently supplied cases for that source hash.
- `incomplete`: a boundary, failure, timeout or repair limit prevented proving the requested result; may include the latest candidate, never interpreted as success.

The result includes source SHA-256, guide digest, oracle count/hash (not the oracle values), bounded attempt records and candidate text. No private history is saved; output may be sensitive, so keep it away from public logs. The endpoint must be trusted even when bound to loopback, and lexical secret filters are not guarantees.

Bounds: 6,000 objective characters, 80,000 encoded source bytes, at most four cases with 8,000 bytes input/expected each, per-case timeout 1–5 seconds, maximum 3 model calls and 3 approved QA attempts, shared monotonic deadline default 180 seconds (1–600), conservative remaining time reserve prior to QA. Inherits strict context/output and isolated CPU/memory/task/process limits. No GPU is required by the QA code; model simulation tests do not invoke live inference.

Candidate tests verify scripted model proposals, wrong output, repair, hidden independent oracles, false QA receipts, explicit guide and QA permissions, guide revocation, deadline and failure handling. An opt-in synthetic test uses a mock model and the real Python sandbox: the first source fails both user cases, one correction passes both. An additional opt-in Rust test uses a trusted existing compiler and mock model, correcting a type error to successful metadata compilation. In addition, a real local compatible CUDA DFlash2 session generated a Python program from an enabled guide and passed all four independent hidden user cases on its first proposal, in the actual isolated laboratory. This demonstrates that workflow on one bounded task, not broad model mastery.

## Español
Un proceso de programación de un solo archivo con una guía concreta previamente habilitada y revisada por su huella. Primero pide al modelo una propuesta JSON. Por defecto sólo entrega un borrador, sin ejecutar nada. Si el usuario autoriza explícitamente el laboratorio y aporta entradas/salidas esperadas, compara el resultado real con esos casos del usuario; el modelo no puede inventarlos, verlos ni cambiarlos. Permite hasta dos correcciones acotadas según errores observados, nunca fuera del aislamiento. Python, C, Rust, JavaScript, TypeScript nativo y Go admiten pruebas si está disponible la herramienta explícita adecuada; C++ admite compilación y sólo puede probarse enlazado con g++ de sistema (no verificado aquí). Los demás lenguajes ofrecen borradores sin ejecución. Una compilación correcta no demuestra el comportamiento y aprobar casos no equivale a dominar el lenguaje. No modifica proyectos, no instala dependencias ni guarda historial.

## Save the exact result
See [GUIDED-SAVE.md](GUIDED-SAVE.md). Review and approve the exact generated source as a separate guarded file operation. The save command does not independently certify the supplied QA receipt.

**JavaScript / TypeScript:** enable the corresponding packaged guide. For approved script QA pass --node /absolute/path/to/node; native TypeScript additionally needs --typescript /absolute/path/to/typescript-linux-x64. Use explicit mode and independent stdin/expected_stdout cases as for other languages. No compiler path or oracle answers go to the model. The same guarded save-code preview can save the resulting candidate. See [SCRIPT-QA.md](SCRIPT-QA.md).

**Go:** habilita la guía go y usa --go-toolchain /absolute/path/to/go1.27.5 para QA autorizada. Código único, biblioteca estándar, sin módulos externos. Para ejecución usa package main. --compile-seconds 20 permite la compilación fría dentro de los límites existentes. El mismo guardado protegido acepta el recibo verificado. [GO-QA.md](GO-QA.md).
