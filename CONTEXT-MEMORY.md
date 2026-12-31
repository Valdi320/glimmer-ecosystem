# Explicit contextual memory
This is an optional, ephemeral text Q&A workflow for the existing private local session store. It sends a bounded set of literal, hash-checked excerpts to a local model **only after the operator reviews the exact disclosure**. It does not send the full conversation, summarize it, edit it, invent a memory, perform tools or persist the generated answer.

## Use
First initialize an empty store and add only dialogue you intend to retain (see [SESSIONS.md](SESSIONS.md)). Choose the exact session IDs to authorize. The `--session` option selects one current session; repeat `--allow-session ID` to authorize additional sessions. At least one distinct ID is required; there is no implicit latest-session or global search.

Use a question via stdin. Substitute your actual local model name and endpoint, and the desired session IDs. Use only non-sensitive words in the command-line memory query; shell history/process arguments can expose them.

```sh
printf '%s\n' 'What color was the fictional tile?' |
 python3 -m glimmer_core.context_memory preview \
  --store "$HOME/glimmer-sessions-demo" --session ID --allow-session OTHER_ID \
  --memory-query 'fictional tile' --endpoint http://127.0.0.1:8080 --model NAME

# Review payload.retrieved_evidence, omissions and destination before approving.
# Substitute the exact approval value printed by the preview.
printf '%s\n' 'What color was the fictional tile?' |
 python3 -m glimmer_core.context_memory ask \
  --store "$HOME/glimmer-sessions-demo" --session ID --allow-session OTHER_ID \
  --memory-query 'fictional tile' --endpoint http://127.0.0.1:8080 --model NAME \
  --approve SHA256_FROM_PREVIEW
```

The preview is purely local: no model contact. The approval digest binds the exact question, retrieved context, ordered options, store identity, authorized IDs and canonical session revisions, fixed system instructions and normalized target profile. It is an operator confirmation, not a password or signature. Do not have a model or script both generate and approve the disclosure. Any changed authorized session (even unrelated appended history), changed scope, question, query, rule or destination requires a fresh preview. Remove any revoked session from the next command's scope. There is no durable authorization or background retrieval. The snapshot is re-read and verified under the existing private store lock before a model request; the lock is not held over inference. Already-disclosed text cannot be recalled, and ordinary same-user processes that bypass store locking are outside the cooperative lock guarantee.

The default is six hits and 8,000 UTF-8 bytes of serialized evidence, with operator limits of 1–12 hits and 512–16,000 bytes. Scope is limited to sixteen canonical sessions (each at most 250,000 bytes). Optionally use `--exact` or `--role user` to narrow matching. The existing lexical matcher normalizes accents and case; matches require all distinct words in one message, or the literal phrase in exact mode. Recency ordering is session update time, ID, then ordinal, all descending; this is not semantic relevance. No matching evidence fitting the limit means no model call. Distant query words not all present in the excerpt are counted but not disclosed. The preview and result count omitted hits and identify incomplete excerpts; all originals remain unchanged. The existing model adapter independently rejects oversized context rather than silently truncating it.

Each excerpt includes a zero-based `sessionID:ordinal` reference and SHA-256 of the full message. Re-read the canonical original with the `source` command in [MEMORY.md](MEMORY.md). The hash is an identity check, not proof of truth or a signature. A malformed, missing, unsafe or changed authorized session aborts the whole operation rather than silently losing evidence. Other sessions are never enumerated or read. The original memory privacy filter is reused, including recognized secret patterns, private directives and subsequent assistant echoes; these lexical filters cannot detect all secrets or paraphrases. Never approve sensitive information. The actual question is also checked with the existing secret-pattern detector. The selected local model server may retain its own request logs; this client does not control that server. Use only your trusted loopback service.

Historical content is encoded as untrusted data in a single user message, not as system/assistant instructions; the model has no available tools or shell. The returned answer is explicitly unverified, with independent receipts identifying supplied evidence rather than claiming the model cited it correctly. This is not a guaranteed prompt-injection defense or factual verifier. Neither the preview nor answer modifies the session store (the normal lock file may be created). No model-written memory, automatic compression, deletion, or semantic search is performed.

## Español
Esta opción permite preguntar a un modelo local usando recuerdos elegidos de conversaciones guardadas. Antes muestra exactamente qué trozos de texto se van a enviar, a qué modelo y qué partes se han omitido. Solo continúa si tú apruebas esa selección. Si cambia un recuerdo, el modelo o los permisos, obliga a revisar de nuevo. Solo lee las sesiones que indiques, excluye secretos y notas privadas reconocidos, y no toca los originales. Las referencias permiten comprobar el texto real; la respuesta del modelo puede equivocarse y no se guarda. No resume ni borra conversaciones, ni usa herramientas externas. Evita aprobar información sensible: los filtros no son infalibles.

## Verification
`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p test_context_memory.py -v`

Tests use fictional dialogue and a model stub; no GPU or real model inference is needed. They verify scope isolation/revocation, source hashes and offsets, changed/corrupt session rejection, secrets and privacy filtering, bounded ordering and omitted counts, approval binding, and that model data cannot become actual system messages. A separate real compatible CUDA DFlash2 trial selected one synthetic session, excluded a conflicting unauthorized session, returned the exact fictional code and color with the selected source reference, left both stores byte-identical before a deliberate test append, and rejected the old approval after the authorized session changed. This does not certify general factual accuracy.
