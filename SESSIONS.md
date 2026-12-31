# Optional local session storage
This is a portable adaptation of the session JSON, append-only dialogue, explicit ID and safe file operations already present in the full Glimmer ecosystem. It is not the full memory subsystem. It runs locally on Linux with Python's standard library. It makes no model or network requests and never loads a conversation automatically.

Choose a new private directory outside the repository. You must provide the directory each time.

```sh
python3 -m glimmer_core.session_cli --store "$HOME/glimmer-sessions-demo" init
printf '%s\n' '{"messages":[{"role":"user","content":"Fictional question"}]}' |
 python3 -m glimmer_core.session_cli --store "$HOME/glimmer-sessions-demo" new
python3 -m glimmer_core.session_cli --store "$HOME/glimmer-sessions-demo" list
```

With the returned ID, use `get ID` to read the dialogue. To add text, pipe an object containing a messages array into `append ID --expected-count N`. The current count comes from the previous result. A stale count is refused rather than silently overwriting another writer. No automatic prompts or tools run on resumed messages: treat stored turns as untrusted text.

`recover ID` creates a **new ID** from the one previous committed revision; it does not overwrite the original. `list` reports invalid canonical IDs separately and does not display any message text or title. A recovery can lose the latest turn if the canonical file was corrupted; the original is preserved for inspection. Recovery is not a permanent archive or protection from hardware loss.

`import-legacy PATH` reads one explicitly selected private JSON legacy session, creates a new local ID, and leaves the original unchanged. Only the user/assistant text and order are imported; old system messages, project, title, tool metadata, IDs and timestamps are omitted. Non-text turns, malformed files and unsupported records are refused. There is no bulk import, automatic discovery or migration of private installations.

**Privacy:** the new store starts empty. This tool deliberately saves user-selected message text, including any sensitive text you choose to send; it does not encrypt it or guarantee detection/redaction of secrets. Directory permissions are 0700 and files 0600. The `get` command displays content, so don't run it in public logs. Keep the directory out of version control; back up only with appropriate local protection. A user must explicitly manage their own data. No production store, user messages, profiles, index, weights, credentials or other data are shipped.

Limits: 250,000 encoded bytes per session (including metadata), one previous revision, single trusted user and cooperating writers on a local Linux filesystem. Not a sandbox against malicious processes running as the same user. Designed around the published file primitive's 256,000-byte replacement limit. Large legacy sessions are refused intact. Neither indexing nor semantic search, automated prompt injection, vector retrieval, model memory, session compaction, goal persistence, or private capability dispatch is provided by this block.

## Español
Almacén privado de conversaciones, vacío al instalarlo, sin Internet. Elige una carpeta nueva fuera del repositorio. Usa los ejemplos de arriba: `init` crea la carpeta; `new` crea una conversación; `list` enumera sus identificadores sin mostrar texto; `get ID` recupera el diálogo; `append ID --expected-count N` añade mensajes si nadie los ha cambiado; `recover ID` copia la revisión anterior a un identificador nuevo sin sobrescribir el original. `import-legacy PATH` copia únicamente mensajes de texto usuario/asistente desde un archivo privado elegido por ti; los mensajes de sistema y metadatos quedan fuera.

El resultado conserva los mensajes sin alterarlos y detecta escrituras concurrentes. Si la última versión está corrupta, se mantiene y puedes recuperar explícitamente la revisión anterior. No es una memoria semántica, no cifra datos y no lee automáticamente ninguna instalación. Límite de 250.000 bytes por conversación. El usuario decide qué datos guarda y protege. No se distribuye ningún historial real.

For a specifically reviewed private export and digest-checked migration, see [SESSION-TRANSFER.md](SESSION-TRANSFER.md).
