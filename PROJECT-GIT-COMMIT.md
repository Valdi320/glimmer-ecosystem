# Reviewed staged-only local Git commit (RC106 preview)

Review every staged changed file, its complete old/new UTF-8 bytes and SHA-256, modes, current parent, exact staged tree and explicit commit metadata. The staged listing is independently matched against a diff of the actual scratch-generated tree. Review is read-only and offline, with a scratch index and object directory. Applying requires the same approval digest and an explicit commit confirmation. No model is involved. Nothing is staged automatically, no push, signing, hooks, remote actions, arbitrary shell, branch creation, or modification of the working files.

```sh
# metadata.json contains {"name":"Example","email":"example@example.net", "message":"Reviewed change", "timestamp":1798770000}
glimmer project-git-commit preview --root /path/to/selected/repo --confirm-inspection < metadata.json
glimmer project-git-commit apply --root /path/to/selected/repo --approve EXACT_REVIEW_DIGEST --confirm-commit < metadata.json
```

This initial scope is intentionally narrow: ordinary owner-controlled SHA-1 Git checkout, loose symbolic HEAD branch, no linked worktrees, submodules, sparse/unmerged index, pending merge/rebase/cherry-pick, alternates, promisor objects, unsafe config, special files, symlinks or hardlinked metadata. At most 12 changed ordinary text/source files, 10 KB each, 22 KB complete JSON review, 2048 index entries, 8192 metadata entries and 128 MiB of Git metadata. Sensitive-looking paths, unsupported text and possible credential patterns refuse the whole operation rather than omit changes. The selected repo and worktree are bound read-only into a network/PID-isolated Linux sandbox; only its ordinary `.git` directory is writable in the apply phase. Fails closed if the sandbox is unavailable.

The apply phase rechecks the exact review under the normal Git index lock. It writes the approved tree/commit objects and prepares an update-ref transaction with the reviewed parent as a compare-and-swap constraint. It verifies the HEAD and branch locks and unchanged index before committing the transaction; verifies the actual commit bytes, parent, tree, metadata and unchanged index afterward. The worktree remains read-only. Failed transactions may leave unreachable approved objects; timeouts or unexpected outcomes are **unconfirmed** and require actual branch inspection, not blind retry. Git locks serialize cooperating writers, not hostile processes sharing the same account privileges or editing repository metadata behind Git's locks. Do not use this helper on an untrusted, shared-write or unusual repository. This is not a generic Git client.

## Español

Revisa únicamente todos los cambios que ya has preparado en Git, junto al contenido anterior y nuevo. Si confirmas exactamente lo revisado, crea un commit local sin añadir otras cosas ni cambiar el archivo de trabajo. No sube nada a internet. Si el repositorio tiene una configuración no admitida, se niega. Los resultados inciertos requieren comprobar la rama antes de repetir.
