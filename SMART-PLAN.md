# Adaptive planning in a single portable conversation

The new assistant entry point connects the original pure planning classifier, existing design/refutation engine and existing local text conversation. It does not execute plans, project changes, tools, web requests, or code. Use the other explicit commands for independently authorized actions. New processes default to intelligent mode regardless of the previous mode.

```sh
glimmer assistant --interactive --endpoint http://127.0.0.1:8080 --model local --store /path/to/private-session-store
```
The session store must already be initialized; add an explicit `--session ID` to continue a chosen session, or omit the store for ephemeral use. Each input line is one prompt. The response is structured JSON with route, mode, candidate or text, and storage outcome. `--reasoning` asks the compatible local API to honor the selected effort; every turn has a bounded time/call limit. Explicit reasoning can be much slower on some models; an incomplete design retains its last valid candidate. In single-prompt mode omit `--interactive` and give the prompt as an argument or standard input.

- Intelligent (default): ordinary queries and small changes receive direct text; local boundary cases use medium-effort brief design (up to 3 review rounds), focused multi-component work up to 6, foundations and serious risks up to 12 with higher effort. Two stable reviews still required; an incomplete design never counts as success.
- Individual: `/plan` arms one maximum-depth plan for the next non-command prompt, then restores the previous mode. `/plan salir` disarms before use.
- Constant: `/modoplan on` requests maximum-depth design for each subsequent prompt, subject to explicit per-turn review/time ceilings; `/modoplan off` returns to intelligent.
- Off: `/planinteligente off` disables automatic planning and routes ordinary prompts to text. `/planinteligente on` restores it. `/estado`, `/ayuda`, `/salir` inspect, explain or leave the session.

The classifier is an adaptation of the original Spanish routing logic with a limited English counterpart. It chooses effort, not authorization. Ambiguous phrases such as "improve the system" request a concrete target instead of inventing one. Explicit Internet research and certain current-information requests require provided verified evidence; the public edition does not have web search. Restrictions are respected; no automatic query is issued. This is not exhaustive semantic classification of every language or all research requirements.

The latest valid candidate is retained even when refinement fails or reaches its limit. An existing explicit session records exactly one user/assistant pair with the resulting plan, without duplicating history. A concurrent change is reported as unsaved, never overwritten or retried. Plans must have a self-contained current objective; prior session text is not authority for actions. The normal direct chat can use the chosen session history. No plan is executed automatically.

## Español
Plan inteligente activado al abrir Glimmer; directo para consultas simples y con profundidad ajustada a una construcción. `/plan` prepara el siguiente encargo con máxima profundidad; `/modoplan on` mantiene ese modo en los siguientes mensajes; cada uno tiene salida. Si hace falta evidencia externa, se pide al operador porque esta edición no tiene búsqueda web. Se conserva el último plan válido sin afirmar que está ejecutado o verificado.
