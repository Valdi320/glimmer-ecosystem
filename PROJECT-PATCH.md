# Guarded, single-file project edit
This separate opt-in command allows a human operator to review and replace the contents of **one existing regular text file** in a specifically selected project. The separate explicit creation option below can instead publish one new absent file. Neither operation is a model tool, automatic edit permission, shell, patch executor, directory creator, deletion feature or Git workflow. The existing read-only capability registry remains read-only. No model is called. The operator supplies proposed full replacement bytes via stdin and grants that exact root and relative file for this operation only.

## Preview, then apply
Choose a dedicated user-owned project folder, and one existing permitted source/text file. Keep a trusted copy or version-control revision of the original yourself before applying. For example, with a fictional source file and a reviewed proposed copy outside it:

```sh
python3 -m glimmer_core.project_patch preview \
  --root "$HOME/project-demo" --file src/demo.py < proposed-demo.py

# Inspect every diff line, before/after hashes, exact root and file,
# byte lengths and newline flags. Substitute the exact approve_sha.
python3 -m glimmer_core.project_patch apply \
  --root "$HOME/project-demo" --file src/demo.py \
  --approve-sha SHA_FROM_PREVIEW < proposed-demo.py
```

The preview makes no project changes and reports a complete bounded unified diff (individual line strings, including original line endings) and exact SHA-256 digests of before and after bytes. The approval hash also binds the original file version and ownership, selected directory identities, operation and any explicitly expected current hash. It is not a secret, signature, durable grant or authentication credential; the human operator must independently review it and must not let a model generate its own approval. A modified proposal, different target or stale file/metadata requires a fresh preview. No automatic retries or multi-file operations are provided.

The atomic replacement is prepared in the already-open target directory using the existing secure-files descriptor primitives and a new guarded helper. It checks the current original against the reviewed inode/version/hash before rename, verifies the result, and syncs file and directory. It preserves ordinary mode/ownership/group and permits an inherited SELinux label only if the new label matches exactly. Special modes, group/world-writable targets or project directories, other extended attributes (including ACLs), symlinks, hardlinks, hidden/sensitive names, path traversal, system roots and missing files are refused. Binary/control/format characters, invalid UTF-8, recognized secret patterns in either full file, empty files, sizes over 64 KiB, more than 1,000 lines, lines longer than 4,096 characters, or a full serialized diff larger than 32 KiB are refused. No diff is silently truncated. These secret filters are heuristic, not infallible; never approve sensitive text.

Cooperating patch processes serialize with an exclusive nonblocking directory lock; a busy directory refuses rather than waiting indefinitely. Close editors or other writers that don't respect this lock. Atomic rename is not an atomic compare-and-swap against arbitrary same-user external writers; it cannot protect a directory that an adversarial process can change at precisely the wrong instant. This client checks all observable identities immediately around replacement and never follows target symlinks, but does not promise security against a hostile same-UID process or filesystem. If an error happens after rename (e.g. power failure or filesystem sync error), the outcome can be uncertain: inspect the target bytes, do not automatically retry. The command creates no automatic backup. A crash before rename may leave a temporary sibling file; inspect before deleting it. Keep the original in your own trusted backup or version-control system.

## Explicit reversal
A rollback is the same one-file operation, applying your supplied **original** bytes only with the current target's expected SHA-256 and a separate reviewed approval:

```sh
python3 -m glimmer_core.project_patch preview --rollback \
 --root "$HOME/project-demo" --file src/demo.py \
 --expect-sha CURRENT_FILE_SHA < original-demo.py
python3 -m glimmer_core.project_patch apply --rollback \
 --root "$HOME/project-demo" --file src/demo.py \
 --expect-sha CURRENT_FILE_SHA --approve-sha NEW_APPROVAL_SHA < original-demo.py
```

This does not infer a previous version or guarantee your supplied original is historical; compare it with the original receipt or trusted version-control revision. It refuses to overwrite later work if its current hash differs. No automatic rollback or backup store is installed.

## Español
Permite cambiar un único archivo de texto existente de un proyecto elegido expresamente. Primero muestra todas las diferencias y los hashes del archivo anterior y del propuesto. Solo se aplica tras tu aprobación independiente del resultado concreto. Rechaza cambios posteriores, rutas peligrosas, enlaces, contenidos sensibles y archivos demasiado grandes. Nunca ejecuta código ni concede permisos al modelo. Si algo falla después de reemplazar el archivo, hay que comprobar qué versión quedó. Guarda el original por tu cuenta; puedes restaurarlo con otra aprobación y el hash actual esperado. No se crean copias de seguridad automáticamente.

## Verification
`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p test_project_patch.py -v`

Tests use entirely fictional temporary files and actual local file operations: preview, explicit apply, reverse, invalid proposals, stale content/metadata, symlinks/hardlinks, same-directory lock, failures before and after rename, sensitive text, exact CLI invocation and sibling preservation. No model, GPU, actual project or third-party dependency is involved.

## Explicit creation of a new file
To save reviewed output from the guided-code workflow, use `--create` and supply only the proposed file bytes (not the model's whole JSON response). The project root and every parent directory must already exist and satisfy the same safety checks. The exact final relative filename must **not exist**. This option is incompatible with `--rollback` and `--expect-sha`.

```sh
python3 -m glimmer_core.project_patch preview --create \
  --root "$HOME/project-demo" --file src/new_demo.py < reviewed-new-demo.py

# Inspect the entire new file shown in diff_lines, byte length, hash, UID/GID,
# mode, path and approval. Use the exact same bytes and root/file for apply.
python3 -m glimmer_core.project_patch apply --create \
  --root "$HOME/project-demo" --file src/new_demo.py \
  --approve-sha SHA_FROM_CREATE_PREVIEW < reviewed-new-demo.py
```

All existing size, lexical secret, filename and text restrictions apply. The complete creation preview must fit the same 32 KiB serialized diff cap; it is never cut off. The approval binds absence of the target, exact content, operation, directory identities and ordinary directory metadata (ownership and mode), and proposed private file mode **0600**, UID and expected GID. Group ownership follows the setgid parent or process effective group; unusual filesystems that produce other metadata are refused rather than silently altered. The only allowed inherited extended metadata is the filesystem's SELinux label, verified unchanged from prepared to published file. Its hash, when present, appears in the verified receipt; the preview cannot know a new inode's actual SELinux label before creation. On systems with path-specific policy rules, use only a project filesystem you trust.

The command writes and syncs a unique private temporary file within the pinned parent directory, rechecks its bytes and identities, then Linux `renameat2(RENAME_NOREPLACE)` atomically publishes those complete bytes without overwriting an extant name, even if a competing writer creates one after preview or during publication. If the primitive or filesystem support is unavailable, the operation fails closed; no unsafe fallback. The published file and parent directory are verified/synced. No new directories, deletion or overwrites are performed. An interrupted operation before publication may leave a hidden temporary sibling; inspect before deleting it. As with replacement, hostile same-UID operations outside the cooperating lock are outside the guarantee.

If the command response is lost or storage sync fails after publication, don't retry automatically. A repeated request refuses the existing target, even when its bytes happen to match. Inspect the existing file using the read-only capability or `sha256sum`, compare with the preview's `after_sha256` and check its private mode and ownership. Matching bytes prove the current content, not that any particular lost request published it. This feature does not automatically remove suspicious files, attach to the model's tool execution, or certify the generated code. It only stores an independently approved artifact; use the guided QA workflow separately.

**Español:** Con `--create` puedes guardar un archivo nuevo revisado, por ejemplo el resultado de programar con Glimmer. Debes elegir la carpeta y el nombre, revisar el contenido completo y aprobarlo. Si el archivo ya existe, incluso si apareció en el último instante, jamás se sobrescribe. Si pierdes la confirmación, comprueba el hash y los permisos del archivo que quedó; repetir la petición no aplica nada. No se crean carpetas ni se ejecuta el código.

Additional creation verification:

`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p test_project_create.py -v`

The tests exercise the actual Linux no-overwrite publication, a competing writer at the exact rename boundary, loss of confirmation, sync failures, unavailable primitive, scope/metadata changes, refusal of existing symlink/hardlink/directory and forbidden content, and the CLI. All fixtures are fictional and independent of real project files.
