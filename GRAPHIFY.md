# Optional Graphify queries

This portable adapter uses a separately installed, explicitly trusted Graphify 0.9.58 (Apache-2.0). It neither includes nor installs Graphify or Python distributions. The first tested setup is Graphify in a UV tool environment with a standalone Linux CPython 3.12.13 distribution. Other versions/setup layouts are not certified.

1. Independently create a Graphify graph, using Graphify's own documented workflow. This adapter does not generate, update, cluster, clone, install or call a model. Select the resulting JSON, and grant the narrowest folder that contains it using [CAPABILITIES.md](CAPABILITIES.md).
2. Supply the trusted Python distribution root (the UV standalone cpython directory, not your home or a venv) and its matching Graphify site-packages directory. Use exact paths selected by the operator. They are mounted read-only and the package version is checked. These are trusted executable dependencies, not downloaded automatically.
3. Example (replace placeholders with your own existing paths and grant):

```sh
printf '%s\n' '{"graph":"graph.json","operation":"path","arguments":["Alpha","Gamma"]}' |
  glimmer graphify-query --registry YOUR_REGISTRY --grant YOUR_GRAPH_GRANT \
    --python-root YOUR_UV_CPYTHON_ROOT --packages YOUR_GRAPHIFY_SITE_PACKAGES \
    --confirm-trusted-runtime
```

Allowed operations: `path` (two labels or IDs), `explain`, `affected` (depth 2), and `query` (1200-token Graphify output budget). All others are refused. The command uses only the explicitly granted relative JSON file; existing project capability rules apply, including the 250,000-byte file limit. This first adapter accepts up to 2,000 string-identified nodes and 5,000 edges, with no dangling endpoints or duplicate JSON keys. Large graphs may require a separately prepared smaller export.

The existing systemd+bwrap QA sandbox is mandatory. Before every query, the sandbox preflight checks isolated namespaces, read-only dependency mounts, no home or GPU devices. This command runs with no network, a disposable workspace and no production write permissions. Graphify can write transient query metadata inside the lab; the graph copy and source grant/digest are rechecked. The visible output is bounded and untrusted graph data, not a verified call graph or proof that the underlying source is up to date. Graphify’s general query matching is heuristic. The adapter requires an exact, unambiguous node label or ID for path/explain/affected and passes the matched ID. Upstream ambiguity warnings or mismatched displayed endpoint identity are marked incomplete. A no-path answer is conservatively unconfirmed (the fuzzy upstream may not expose resolved endpoints). This prevents a demonstrated fuzzy match from returning a route for an unknown ID. The output remains untrusted data.

## Local validation

Opt-in tests require the explicit paths:

```sh
GLIMMER_GRAPHIFY_REAL=1 GLIMMER_GRAPHIFY_PYTHON=YOUR_UV_CPYTHON_ROOT \
  GLIMMER_GRAPHIFY_PACKAGES=YOUR_GRAPHIFY_SITE_PACKAGES \
  python3 -m unittest discover -s tests -p test_graphify_real.py
```

Tests exercise three nodes and a larger synthetic graph with 300 nodes and 359 edges. No source project is indexed or modified by the tests. See [Graphify upstream](https://github.com/Graphify-Labs/graphify) for its own installation and licensing information.

## Build a selected-source graph (RC38)

A separate explicit command builds a local artifact using Graphify's own code-only `update` in the same mandatory offline sandbox. It copies at most 16 individually selected code files (256,000 bytes total) read through the existing grant, checks exact source hashes before and after, and validates that graph nodes and edge source references refer to selected files and that every selected file is represented. The standard node-link graph produced by Graphify is used as-is, with no custom graph conversion. The original source files and existing graphs are not changed.

```sh
printf '%s\n' '{"paths":["alpha.py","beta.py"]}' |
  glimmer graphify-build --registry YOUR_REGISTRY --grant YOUR_SOURCE_GRANT \
    --python-root YOUR_UV_CPYTHON_ROOT --packages YOUR_GRAPHIFY_SITE_PACKAGES \
    --confirm-trusted-runtime > graph-receipt.json
```

The receipt includes the exact `graph_text`, its SHA-256, source paths and digests, graph counts, and visible limits. Keep the receipt private if the source is private. The result is a static extraction, not proof of actual runtime calls or completeness.

To save the reviewed graph inside a chosen project, reuse the existing no-overwrite patch preview and apply. These commands use exactly the graph bytes from the receipt, without adding a newline:

```sh
python3 -c 'import json,sys;sys.stdout.write(json.load(sys.stdin)["graph_text"])' < graph-receipt.json |
  glimmer patch preview --root YOUR_PROJECT_ROOT --file graphify-out/graph.json --create

# Only after inspecting and approving that preview:
python3 -c 'import json,sys;sys.stdout.write(json.load(sys.stdin)["graph_text"])' < graph-receipt.json |
  glimmer patch apply --root YOUR_PROJECT_ROOT --file graphify-out/graph.json --create --approve-sha EXACT_PREVIEW_SHA
```

The target directory must already exist, and the graph file must not exist. The existing patch byte, line and preview limits remain in force; larger graph artifacts need a separately reviewed destination. Verify the source snapshot is still current before approval; saving an artifact is not a guarantee of graph freshness. The `graphify-query` command can then query the new graph through an explicit read grant.

### Real test results and limitations

The Python two-file test produced four nodes and five edges, including the actual Python call between selected files. The graph was saved via an independently approved no-overwrite operation and re-read by Graphify path. The graph extraction excluded an unselected source and did not execute it.

The Rust two-file test produced four nodes and two containment edges, deterministically with the same digest when the selection order was reversed. **It missed a real cross-module Rust call.** Graphify 0.9.58 must not be used as the sole authority for Rust impact analysis; use actual source or compiler/LSP evidence for that. No general language coverage or program behavior is certified.

## Let the local model query an existing graph (RC42)

The existing bounded `tool-chat` may advertise Graphify for the current turn. Explicitly grant project read permission, select the Graphify operation and trusted runtime, and confirm local disclosure:

```sh
printf '%s' 'Find which nodes may be affected by changing Alpha.' |
  glimmer tool-chat --registry YOUR_REGISTRY --grant YOUR_GRAPH_GRANT --allow project_graphify_query \
    --confirm-local-disclosure --confirm-trusted-runtime \
    --graphify-python-root YOUR_UV_CPYTHON_ROOT --graphify-packages YOUR_GRAPHIFY_SITE_PACKAGES \
    --endpoint http://127.0.0.1:8080 --model YOUR_LOCAL_MODEL --seconds 120
```

The model may propose `graph`, `operation` (query, path, explain or affected) and `arguments`. Fixed host checks enforce the selected read scope, original grant identity inside the read lock, exact known node identities for explicit operations, bounded time and receipts. Neither graph construction nor updates, external searches, file writes or arbitrary CLI actions are advertised. Graphify output remains untrusted and may be incomplete.

Both `project_graphify_query` and `project_rust_lsp` may be explicitly enabled in the same conversation with their corresponding trusted runtime paths. Use Rust Analyzer to verify specific Rust definitions when a Graphify snapshot is incomplete or ambiguous. A missing graph edge is not proof that a call does not exist.

Real local DFlash test: the model used the actual Rust graph with its omitted cross-module call, consulted Graphify affected first and Rust Analyzer definition second, then correctly distinguished "no affected nodes found" from no actual call. It identified util.rs line 0, characters 7–12 and cited both hashed receipts. No runtime execution was claimed.
