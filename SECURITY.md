# Scope and security

This edition does not execute plans, connect to public APIs, search the internet, manage GPUs or launch model servers. It has no bundled model, credentials or user history. You authorize every explicit local API endpoint and solver executable yourself.

The CLI directly uses HTTP on numeric loopback; localhost is normalized to 127.0.0.1. It refuses redirects, unexpected tools and incomplete model text, bounds payload sizes, and does not dispatch model tool calls. The optional key is read from the explicitly named environment variable and sent to that local endpoint only. Keep the model server trusted and correctly configured. No claim is made that another process listening on loopback is trustworthy.

The file primitives anchor operations to directory descriptors and reject symlinks. They are **not a complete access-control sandbox**; a caller must authorize each path. The default CLI only reads stdin and, if requested, creates a new output file (no overwrite). The explicit trusted solver path is executed to solve finite constraints. Neither the CLI nor solver executes arbitrary model-proposed commands.

The planner's stable status means the configured model supplied two consecutive stable reviews, not that the plan is correct or has been implemented. Finite constraint results certify the given formalization and bounded solver result; they do not prove all real-world facts or all possible interpretations.

The public edition does not ship private project action handlers, tools, GPU orchestration, credential storage, or the full private supervisor and audit pipeline. Do not mix it with private data by copying a live installation.
