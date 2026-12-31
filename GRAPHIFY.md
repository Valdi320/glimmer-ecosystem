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
