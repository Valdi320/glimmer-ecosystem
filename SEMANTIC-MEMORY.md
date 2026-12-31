# Semantic memory / memoria semántica

Optional CPU-only ephemeral retrieval from one explicitly selected portable session. It reuses the native E5 embedding worker and 320-character chunks with 240-character stride. No GPU, network, automatic model downloads, background service or persistent vector index. The selected session is filtered through the existing privacy view; it is rechecked after inference. The returned reference and SHA correspond to canonical message text and can be verified by the existing memory source command. A similarity score is only a retrieval candidate, not factual proof.

## Separately installed trusted dependencies

The exact quantized model and tokenizer are available upstream:
- [Xenova multilingual-e5-small quantized ONNX](https://huggingface.co/Xenova/multilingual-e5-small/blob/main/onnx/model_quantized.onnx), expected SHA-256 `f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193`.
- [Tokenizer](https://huggingface.co/Xenova/multilingual-e5-small/blob/main/tokenizer.json), expected SHA-256 `0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39`.

Install them separately under their original terms. No weights are bundled. The tested runtime is a trusted standalone UV Python 3.13 root with separate site-packages containing numpy 2.3.4, onnxruntime 1.23.2 and tokenizers 0.22.1. Dependencies are not fetched or installed by Glimmer. Use the actual root and site-packages paths; they are mounted read-only along with the exact two model files. The model uses CPUExecutionProvider exclusively.

```sh
printf '%s' 'Where did we discuss electric motorcycle range?' | ./glimmer semantic-memory --store /absolute/private/sessions --session SESSION_ID --python-root /absolute/cpython-3.13.15-linux-x86_64-gnu --packages /absolute/site-packages --model /absolute/model_quantized.onnx --tokenizer /absolute/tokenizer.json --confirm-local-embedding
```

At most 96 selected messages and 128 chunks per run. For long sessions specify `--start` and `--end` (exclusive) and smaller ranges; it refuses a larger range rather than silently leaving out messages. Use `--role user` to retrieve only user messages; `--min-score` changes the relevance cutoff (default 0.78). It does not summarize automatically, retrieve across other sessions, or infer that a hit is true.

En español: busca por significado, no solo por palabras exactas, sobre una sesión escogida. Usa un modelo multilingüe y devuelve la referencia al texto original. Se ocultan las notas excluidas, no se guarda un índice persistente y no se envía el historial por internet.

## Ask a model with approved semantic evidence

The existing `memory-chat` command now also accepts semantic retrieval. Select exactly one explicit session, all four local E5 paths, and `--confirm-local-embedding`. Do not use `--exact` or `--allow-session` with this mode. The normal preview/approval mechanism remains mandatory before sending excerpts to the explicitly configured local language model.

```sh
printf '%s' 'What is the range of the electric motorcycle?' | ./glimmer memory-chat preview --store /absolute/private/sessions --session SESSION_ID --memory-query 'motorcycle range' --semantic-python-root /absolute/cpython-3.13.15-linux-x86_64-gnu --semantic-packages /absolute/site-packages --semantic-model /absolute/model_quantized.onnx --semantic-tokenizer /absolute/tokenizer.json --confirm-local-embedding --endpoint http://127.0.0.1:8080 --model local
```

Review the returned evidence and repeat the same command with `ask` and `--approve EXACT_PREVIEW_SHA`. The current session and exact excerpts are revalidated and the preview digest must still match. Any cited references must belong to that preview. The model's statement is not certified true simply because its citations are valid. No session is appended or saved. The optional scope can be narrowed with `--semantic-start`, `--semantic-end` and `--semantic-min-score`.

En español: se puede hacer una pregunta y utilizar recuerdos por significado, pero se mantiene la vista previa y la aprobación. Antes de responder se verifica de nuevo que el mensaje original no cambió y que las referencias citadas existen en esa selección.

## Optional private vector cache

The default live retrieval remains ephemeral. The optional `semantic-index` command creates a new private derived cache for a single explicitly selected message range. It stores embeddings and canonical references/hashes, not raw conversation text. Embeddings can themselves reveal semantic information; do not share the index. The index's parent directory must be private/user-owned and the file is private. No automatic background index or global scope is added.

```sh
./glimmer semantic-index build --store /absolute/private/sessions --session SESSION_ID --index /absolute/private/lab/index.json --python-root /absolute/cpython-3.13.15-linux-x86_64-gnu --packages /absolute/site-packages --model /absolute/model_quantized.onnx --tokenizer /absolute/tokenizer.json --confirm-local-embedding --confirm-create
printf '%s' 'motorcycle range' | ./glimmer semantic-index search --store /absolute/private/sessions --session SESSION_ID --index /absolute/private/lab/index.json --expected-index-sha REVIEWED_INDEX_SHA --python-root /absolute/cpython-3.13.15-linux-x86_64-gnu --packages /absolute/site-packages --model /absolute/model_quantized.onnx --tokenizer /absolute/tokenizer.json --confirm-local-embedding
```

Search reconstructs each indexed excerpt from the current canonical session and checks its SHA and metadata before ranking. A changed source requires an explicit new cache. Appends outside the selected range can reuse that fixed range, but the result reports that the entire current session was not searched. For approved memory conversations, add `--semantic-index /absolute/private/lab/index.json --semantic-index-sha REVIEWED_INDEX_SHA` to both preview and ask. The index range is fixed; the preview/approval is still invalidated by a changed session. No existing index is overwritten.

The E5 process now loads the model and tokenizer once per retrieval and keeps query embeddings independent of passage-batch padding. A 128-chunk synthetic test returned the same canonical source and score with live retrieval and the cached query; the cache does not certify the underlying statement.


## Incremental index extension (RC77)

If a selected session has new messages, extend a previously verified private
cache into a **new** private JSON file instead of rebuilding every embedding.
Use the same explicit store/session, E5 runtime artifacts and original index
hash as for the existing query, and specify a larger end position:

```sh
glimmer semantic-index extend --store /YOUR/PRIVATE/sessions --session SESSION_ID \
  --index /YOUR/PRIVATE/cache/old.json --expected-index-sha OLD_SHA256 \
  --destination /YOUR/PRIVATE/cache/new.json --end NEW_END \
  --python-root /YOUR/E5/PYTHON --packages /YOUR/E5/site-packages \
  --model /YOUR/E5/model.onnx --tokenizer /YOUR/E5/tokenizer.json \
  --confirm-local-embedding --confirm-create
```

The previous start/role cannot change. The existing limit of 96 messages and
128 chunks per selected index is retained. The receipt contains the new index
hash, reused chunks, newly selected chunks, re-embedded tail chunks and total
actual embedded chunks. E5 int8 embeddings can depend on batch padding:
adding a message to the last incomplete batch requires re-embedding that batch
with the new rows. Completed batches are reused exactly; if no newly selected
chunk matches the fixed role, no embedding call is necessary. A canonical
source change, replaced cache, wrong scope, existing destination, changed
runtime or session revision during extension is refused. No raw excerpt is
written. The new cache uses the same format as before and works with normal
search and approved multi-session context; use its new manifest SHA.
Old caches remain unchanged and can still be searched for their earlier scope.

En español: el índice nuevo reaprovecha los lotes completos anteriores y
recalcula como máximo el último lote incompleto más los fragmentos nuevos.
No borra ni modifica el índice antiguo y no explora otras conversaciones.
