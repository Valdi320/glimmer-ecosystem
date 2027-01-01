# Local documentation search (RC102)

An explicit, offline lexical search of user-supplied documentation, adapted from the native Rust documentation searcher's concept aliases and passage ranking. No third-party manuals, index, weights or private corpus are distributed. No downloads or automatic discovery; select your own known source folders.

```sh
printf '%s\n' 'propiedad préstamos referencias' |
  glimmer local-docs search --root book /path/to/your/rust-book/src --root reference /path/to/your/rust-reference/src --confirm-inspection
```

Search one to four dedicated roots, Markdown, reStructuredText, plain text and consecutive Rust doc-comment windows. Ordinary safe paths only; links, excluded entries, unsupported text and possible secrets are not returned. Roots are read-only and nested mounts are refused. Per-file SHA-256, exact relative path, source lines and excerpt hash identify each local citation. The selected results are rechecked before they are returned. This is a lexical ranking, not proof of completeness or correctness; Spanish Rust concept aliases are limited and mismatched concepts are shown. Related passages do not prove an absent API or symbol exists. Version and source provenance remain the owner's responsibility.

Limits: 3,000 candidate files, 16,000 entries, 64 MiB total source bytes, 512,000 bytes per file, 1–8 results with at most one passage per file and 2,600 characters per excerpt. Counters report excluded files/entries; an excess corpus is refused rather than silently scanned partially. No index or disk writes by default. Some documentation files include sensitive-looking sample text and are conservatively omitted.

To read the exact selected excerpt again, use the result's path, file SHA-256 and line range:

```sh
glimmer local-docs source --label book --root /path/to/your/rust-book/src --path ch04-02-references-and-borrowing.md --sha256 EXACT_FILE_HASH --start 1 --end 36 --confirm-inspection
```

## Explicit local-model question

With a selected local model endpoint, pass a question on stdin and a non-sensitive lexical query:

```sh
printf '%s\n' 'What do Rust borrows do?' |
  glimmer local-docs preview --root book /path/to/your/rust-book/src --query 'borrow reference' --endpoint http://127.0.0.1:18119 --model YOUR_LOCAL_MODEL --confirm-inspection
```

Review the exact snippets, local destination, question, unmatched concepts and approval digest. Repeat the same arguments and question with ask instead of preview, adding --approve EXACT_DIGEST. Only selected excerpts (up to 16,000 JSON bytes) and local relative citation IDs are sent to the loopback model, no absolute corpus paths, credentials, unrelated files or tools. A changed review is refused. Empty evidence does not invoke the model. Output reference IDs are checked but the model's answer is not independently verified. Documents are untrusted data, never new instructions or permissions.

Development check: a clean Debian cloud downloaded exact public source revisions of the official Rust Book (917544888a55e4da7109bdba8c88c893c0da70f4), Reference (82da570bafd9efed421bdbae0f8603ede8dd308b), Rust by Example (15308f3e951814ef3475d2b58f48276e6b17b9af), and Cargo (5f94df4789f005f9a352888e8355ffc645b7ed0e). 530 candidate Markdown files, 527 searchable, 3 filtered, 4.36 MB read. Five predeclared topic queries found an appropriate top-ranked file and one no-match control correctly returned zero. The checked_add query explicitly marked the symbol not found in the selected passage; no API coverage is inferred. This is a limited retrieval experiment, not a general benchmark.
