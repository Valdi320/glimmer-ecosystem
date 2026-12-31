# Explicit project capabilities (RC6)

This component makes a small portion of the original project-tool ecosystem usable on a fresh machine. It starts with an **empty local registry**. It supports manually authorized list, read and literal search inside a chosen project folder or subfolder. It does not execute model requests, shell commands, builds, writes, web requests, downloads, third-party tools or arbitrary manifests.

First create a dedicated registry outside the repository:

```sh
python3 -m glimmer_core.capability_cli --registry "$HOME/glimmer-capabilities-demo" init
python3 -m glimmer_core.capability_cli --registry "$HOME/glimmer-capabilities-demo" status
```

Choose your own existing project directory and explicitly grant the minimal capabilities needed. Replace the illustrative project path with your chosen project. `--scope .` means the entire selected project; prefer a narrow existing source subfolder.

```sh
python3 -m glimmer_core.capability_cli --registry "$HOME/glimmer-capabilities-demo" grant demo \
 --root "$HOME/my-demo-project" --scope src \
 --allow project_list --allow project_read --allow project_search

python3 -m glimmer_core.capability_cli --registry "$HOME/glimmer-capabilities-demo" schemas demo
printf '%s\n' '{}' |
 python3 -m glimmer_core.capability_cli --registry "$HOME/glimmer-capabilities-demo" invoke demo project_list
printf '%s\n' '{"path":"main.rs","start":0,"length":1600}' |
 python3 -m glimmer_core.capability_cli --registry "$HOME/glimmer-capabilities-demo" invoke demo project_read
printf '%s\n' '{"query":"fictional","limit":20}' |
 python3 -m glimmer_core.capability_cli --registry "$HOME/glimmer-capabilities-demo" invoke demo project_search

python3 -m glimmer_core.capability_cli --registry "$HOME/glimmer-capabilities-demo" revoke demo
```

The registry persists only the explicit directory selection, its identity, the relative scope and selected operations. Denied-by-default: no grant means no schema or invocation; existing grants cannot be expanded implicitly, revoke and grant again to change them. Root and scope inode identities are rechecked every invocation, so replacing either directory does not silently transfer permission. The registry lock serializes changes and reads (an invocation already in progress finishes before revoke returns). Files are read using directory descriptors and no symlink traversal. The selected scope is the root of all relative file arguments; absolute paths, traversal, hidden names, suspicious credential paths, generated directories and hardlinked files are excluded. Dedicated roots only; broad system/home roots are refused.

Schemas are descriptive and validated against the fixed implementation. There is no model protocol executor. A model or arbitrary text cannot grant itself access through this API unless some separate host deliberately gives it the user's CLI authority; do not do that. Keep permission management in the user/operator interface and treat output text as untrusted data.

Read accepts bounded UTF-8/UTF-8 BOM text only and scans the entire allowed file for known secret patterns before returning even a page. Search uses literal case-insensitive matches, not a regular-expression language; each hit reports actual path, raw file SHA-256, line number and column, excerpt and whether the match fits inside the excerpt. List reports candidate paths, not verified contents. No claim is made about excluded/skipped or unreadable files. Result hashes are receipts of the observation returned, not digital signatures or guarantees that a source is truthful. Results are not persisted by this module.

Privacy and limits: grants and chosen paths are stored in the user's private local directory (0700/0600), not included in this repository. Content and result receipts may be sensitive, so keep them away from shared logs and do not commit your own registry. Secret patterns are conservative but **not** infallible DLP: binary data, logs and suspicious paths are refused, known secret text patterns block the whole file, but arbitrary secrets or private information can still appear in otherwise allowed text. Select only project folders you intend to inspect. This is not a sandbox against malicious processes running as your same user or privileged filesystem adversaries. No process or tool is launched.

Maximum 32 grants, 1,024 directory entries and 256 candidate source files per scan, 12 directory levels, 250,000 bytes per text file and 8 MiB data read per search, 50 hits, 4000 Unicode characters per page. Exceeded traversal bounds refuse the request; files that cannot be read within the remaining budget are reported as unreadable. Narrow the scope or page the selected file. Read and search never modify project contents.

## Español
Un registro vacío de permisos, sin concesiones automáticas. Elige la carpeta de un proyecto y el ámbito exacto (preferiblemente una subcarpeta). Autoriza por separado listar archivos, leer texto y buscar coincidencias literales. Si una operación no está permitida, se rechaza; para cambiar permisos debes revocar y volver a concederlos explícitamente. No atraviesa enlaces ni permite salir de la carpeta, y filtra nombres sensibles y textos con patrones reconocidos de secretos. Los resultados incluyen el hash del documento y una huella de la observación. Los filtros no garantizan detectar todos los datos privados. No se ejecutan instrucciones del modelo, comandos ni programas externos. No se modifica ningún proyecto.
