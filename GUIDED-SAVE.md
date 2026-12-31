# Save a guided-programming result
The guide-based programming workflow produces one complete JSON result, not a project edit. This optional, separate command extracts only its exact candidate source and passes it through the previously reviewed one-file [project patch/create guard](PROJECT-PATCH.md). It never asks a model to write a file, runs no program or compiler, and does not apply model-generated patches automatically.

## Review and save
First produce a guided-code result using [GUIDED-CODE.md](GUIDED-CODE.md). Keep the complete result JSON privately (for example redirect the command's stdout to a user-chosen new file with a shell configured not to overwrite existing files). Keep that same file unchanged. Do not pipe model output straight into an approval.

Choose an exact dedicated project folder and one relative source filename. Use exactly one of `--create` (target absent) or `--replace` (target existing). The root and all parent directories must already exist. For replacement you can additionally require the original file's current hash via `--expect-sha`. Example for an independently reviewed candidate:

```sh
python3 -m glimmer_core.guided_save preview --create \
  --root "$HOME/project-demo" --file src/demo.py < guided-result.json

# Review the reported QA scope/status, result and source hashes,
# full bounded diff, destination, operation and permissions.
python3 -m glimmer_core.guided_save apply --create \
  --root "$HOME/project-demo" --file src/demo.py \
  --approve-sha GUIDED_SAVE_APPROVAL_SHA < guided-result.json
```

The outer approval specifically binds the full original JSON bytes, its structured status, guide digest, exact source hash, target, operation, independent file preview and scope. Even whitespace or explanation changes to the result require another review. The underlying file approval is recomputed and revalidated during apply, rather than replaced by the guided result's status. No JSON metadata, oracle or explanation becomes file contents: only the exact UTF-8 bytes of the candidate `source` are written. No receipt is stored automatically. If acknowledgement is lost or publication outcome is uncertain, follow the guarded patch/create inspection rules; no automatic retry.

## Status is a claim, not a new verification
The incoming JSON must match the complete current guided-code result schema, including candidate language/source/explanation and source digest, a guide digest matching the bundled guide, attempt ordering, bounded distinct source hashes, the final source identity, compatible QA mode/language/status, oracle count/hash, and coherent phase/case receipt records. Incomplete results, unknown fields, contradictory or malformed receipts, or a stale source/target are rejected. The bundled guide check is not a new QA authorization; historical enabled-registry state is not read. A changed bundled guide requires new output. The original guided-code workflow checks actual oracle inputs and expected outputs; those values are deliberately absent from the returned JSON.

The loader therefore reports the **provided** result's status; SHA-256 guarantees content identity, not that the result came from a genuine model or that a compiler or independent user case actually ran. A crafted but internally consistent JSON can assert tests passed. This command does not certify anything about behavior, and sets `qa_independently_verified_by_save: false` on all receipts. For renewed verification, run the explicitly approved independent QA workflow separately.

- `user_cases_pass`: incoming result reports passing the named count of independent user cases; no wider correctness claim.
- `compile_only_pass`: incoming result reports compilation only, no behavior claim.
- `unverified_draft`: no execution claimed; supply explicit `--allow-draft` in BOTH preview and apply. It remains a draft.
- `incomplete`: refused, even with `--allow-draft`.

The save module permits the already supported matching file extensions for Python, Rust, C, C++, C#, Go, JavaScript, TypeScript, Lua and SQLite SQL. Use an explicit `.txt` for a neutral, unexecuted textual copy of any bundled language, including other experimental guides; it does not rename files or expand write permission. Source and receipt are bounded and checked, using the existing source/text validators; the complete diff must fit the 32 KiB serialized preview and source at most 64 KiB, so some otherwise valid large generated programs cannot be saved through this small-file command. No source is silently shortened. Lexical secret rules remain heuristic: avoid confidential results and inspect the preview. Creation and replacement permissions, link/path protections, concurrency constraints, metadata limits and durability caveats are inherited unchanged from [PROJECT-PATCH.md](PROJECT-PATCH.md).

## Español
Permite guardar en un archivo el código que ya produjo Glimmer, sin que Glimmer tenga permiso de escritura. Entregas el JSON completo del resultado, eliges el proyecto y archivo exactos, revisas todas las diferencias y apruebas el hash mostrado. Solo guarda el código, nunca la explicación ni los datos de las pruebas. Comprueba que el resultado y sus huellas encajan, pero no vuelve a compilar ni ejecutar nada: el estado de pruebas procede del JSON que tú le das y no es una certificación independiente. Un borrador exige que lo señales expresamente y sigue siendo un borrador; un resultado incompleto se rechaza. Si cambia el resultado o el archivo, hay que revisar de nuevo.

## Verification
`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p test_guided_save.py -v`

The tests cover actual fictional file publication through the CLI and guarded create/replace operations; a real guided workflow with a scripted model and mock QA passes its actual returned result through the save wrapper. Negative tests cover contradictory QA receipts, source/hash mismatch, unknown fields, incomplete output, draft acknowledgement, changed result including formatting, language extension changes, scope changes, and stale target between the wrapper and underlying writer. Those unit tests do not invoke GPU or actual QA. A separate end-to-end filesystem run used the actual RC14 local-model C result, refused a change to the result bytes, saved exactly the reviewed candidate with its source hash, and separately re-ran all four original independent cases in the isolated C laboratory; all passed.
