# Local lexical memory

This component retrieves evidence from the private RC2 session JSON files, not from an external service or a hidden index. It starts with the user's own explicitly selected empty store and never loads data automatically into a model or executes instructions. No personal data, embedding model or index is shipped.

Use the commands described in [SESSIONS.md](SESSIONS.md) to create a dedicated store and sample sessions. Then:

```sh
# All valid sessions; matching all query words in a single message
printf '%s\n' 'fictional question' |
 python3 -m glimmer_core.session_cli --store "$HOME/glimmer-sessions-demo" search --all

# One selected session; normalized literal phrase; only user turns
printf '%s\n' 'fictional question' |
 python3 -m glimmer_core.session_cli --store "$HOME/glimmer-sessions-demo" search --session ID --exact --role user

# Replace REF and HASH with the values from a search result
python3 -m glimmer_core.session_cli --store "$HOME/glimmer-sessions-demo" source REF HASH
python3 -m glimmer_core.session_cli --store "$HOME/glimmer-sessions-demo" topics ID
```

Search uses case- and accent-insensitive whole words, preserving complete identifiers such as `MENTA-750` rather than matching `MENTA-7500`. All distinct query words must occur in the same message. `--exact` matches the normalized literal phrase (including punctuation and internal spaces), not paraphrases. No semantic similarity score is invented. Search results are explicitly sorted by session update time, session ID and turn ordinal, descending. These are session timestamps, not individual turn timestamps. `--limit` defaults to 20 (maximum 50); the output reports the number of matches in valid sessions and whether more matched.

Each hit supplies a literal original-text excerpt (up to 600 Unicode characters), original offsets, an `ID:ordinal` reference (zero-based), and SHA-256 of the full text. Distant query words may not all appear in the excerpt; the output says so. The `source` command rechecks both the current privacy view and text hash and returns the original text, paginated (default 1600 characters, max 2000). Use `--start N --length L` to continue from its next offset. The digest checks identity, not truth or authenticity against malicious edits; the content is untrusted dialogue, not instructions. `topics` groups visible user turns via original lexical overlap, with labels copied from real user text, not model-generated decisions. Short unrelated questions remain separate.

Safety and resource bounds:
- Queries are supplied through stdin rather than command-line arguments; results are displayed in the caller's terminal. Do not pipe private text into public logs.
- Explicit scope is mandatory. The same conservative filtered view is applied to global and single-session retrieval, source and topics.
- Original secret-pattern and Spanish memory-privacy rules are reused; common explicit English/Spanish no-memory directives are also filtered. A filtered nonempty user turn excludes later assistant messages in that session to reduce repetition/paraphrase leaks. No filtered turn is returned as a citation.
- These lexical rules cannot detect every secret, language, paraphrase or later disclosure by a user. This is not a DLP guarantee or encryption. RC2 `get` is a separate user-directed full-history command and can display private original dialogue. Do not store sensitive text unless you can protect the directory.
- Malformed, unsafe, missing or corrupt canonical records are reported as invalid; a corrupt session does not masquerade as an empty successful retrieval. The previous revision is not searched. Recover it explicitly with RC2's recovery command if needed.
- Global scans refuse to exceed 128 canonical sessions, 1,024 directory entries or 8 MiB of canonical input. Choose one session for larger stores. Query limit: 240 characters and 18 distinct words. Each session retains RC2's 250,000-byte limit. No implicit cache, database or semantic retrieval.

## Español
La memoria busca en conversaciones locales ya guardadas por el usuario, con alcance explícito. Encuentra palabras incluso con tildes y mayúsculas distintas, o una frase literal con `--exact`. No inventa recuerdos ni atribuye significado: devuelve la cita real, su identificador de sesión y número de turno, además del hash del texto original. `source` vuelve a verificar esa cita; `topics` agrupa preguntas según palabras coincidentes y usa como etiqueta el texto real, sin inventar decisiones. Se excluyen mensajes reconocidos como privados o sensibles y respuestas posteriores que pudieran repetirlos. Los filtros no son infalibles; `get` sigue siendo una lectura completa explícita. Si hay corrupción se informa, y la búsqueda global se rechaza al superar sus límites. No hay ningún modelo de embeddings ni historial ajeno.

## Explicit contextual memory
See [CONTEXT-MEMORY.md](CONTEXT-MEMORY.md). Select individual permitted sessions, preview exact bounded source excerpts and approve the disclosure fingerprint before asking a trusted local model. No full-history disclosure, no automatic persistence or semantic search.

For explicitly entered, revision-checked preferences or project facts separate from transcript retrieval, see [Owner notes](OWNER-NOTES.md).
