# Explicit multi-session hybrid memory / Memoria híbrida entre sesiones

The new command reuses private per-session [semantic indexes](SEMANTIC-MEMORY.md).
It does not scan every session or send history to a language model. Build
the indexes separately using the existing scoped, confirmed `semantic-index`
command; retain the exact SHA-256 returned for each index.

A query JSON file has only a question and its explicit reviewed scope:

```json
{
  "query": "motocicleta batería",
  "scope": [
    {"session":"FIRST_SESSION_ID","index":"/absolute/private/first.json","index_sha256":"FIRST_REVIEWED_SHA"},
    {"session":"SECOND_SESSION_ID","index":"/absolute/private/second.json","index_sha256":"SECOND_REVIEWED_SHA"}
  ]
}
```

Replace the placeholder IDs, paths and digests with real approved values.
Use the same pinned CPU E5 runtime as for building the individual indexes:

```sh
./glimmer semantic-multi --store /absolute/private/sessions \
  --python-root /absolute/python --packages /absolute/packages \
  --model /absolute/model.onnx --tokenizer /absolute/tokenizer.json \
  --confirm-local-embedding < query.json
```

The command computes one local query vector. It ranks indexed chunks
across one to eight distinct approved sessions, combines lexical and
semantic ranks (lexical weight 1.05, semantic weight 1.0), and returns
bounded canonical excerpts with ref, message SHA-256, source offset and
retrieval path. Semantic score is the best indexed chunk of a message,
not proof of a claim. In hybrid mode lexical matching requires all
normalized words in the same indexed chunk, or a literal phrase with
`--exact`. Use `--mode semantic` for meaning-only retrieval. Control
`--min-score`, `--limit` and `--max-bytes`; the latter caps the actual
evidence excerpts and associated hit metadata.

All indexes are pinned by the owner and canonical source metadata must
match before and after the query. A changed indexed message, changed
index, duplicate or unapproved index is refused. Appending a message
does not silently add it to the old cache: the response explicitly marks
the old scope incomplete. Existing data remains private, and score/rank
is not evidence until the quoted source is checked. No global session
enumeration, no additional index persistence, no API or GPU.

The real CPU E5 test retrieved an electric motorcycle battery discussion
from two separate synthetic sessions in English and Spanish while the third,
unselected session was excluded.

En español: elige únicamente los índices de las conversaciones que quieres
consultar. Glimmer recupera fragmentos por significado y palabras exactas,
verifica el origen, y señala cuándo una conversación ha seguido creciendo
sin actualizar el índice. La búsqueda devuelve citas; no las envía por su
cuenta a una IA ni certifica que todo lo dicho en ellas sea verdad.
