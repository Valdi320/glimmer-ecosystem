# Local conversational interface

This command connects the existing local-only model client and the existing session store. No arbitrary tools, external API, automatic history discovery, or hidden retrieval.

Start a trusted local inference server (see RUNTIME.md for the optional portable companion if included), then:
```sh
python3 -m glimmer_core.chat --endpoint http://127.0.0.1:18119 --model MY_MODEL 'Hello'
```

To persist conversation, initialize an explicit fresh private store with session_cli, then use:
```sh
python3 -m glimmer_core.chat --endpoint http://127.0.0.1:18119 --model MY_MODEL --store "$HOME/glimmer-sessions-demo" 'Remember the fictional code NACAR-17'
```

Use the returned session ID with --session for the next turn. No implicit application history is sent. The selected session's plain user/assistant messages are included in each request to the explicitly configured trusted local endpoint. The existing bounded client refuses overlong context; no silent truncation or hidden summary. The pair of user and assistant messages is saved atomically, only after a valid answer. A concurrent change is reported as unsaved rather than automatically retrying or silently writing an answer to different context. Inspect the session before retrying.

If the endpoint needs a private API key, use --auth-env with the name of the environment variable you set; never commit the key. Tests use synthetic text and a loopback mock. An additional real local CUDA DFlash2 trial ran two independent chat processes, preserved four dialogue turns under the same session ID, recovered the exact fictional code and time, and searched the original source without changing the saved session. The owned runtime then closed and released the port. This verifies one compatible engine/profile, not all models. This is ordinary text chat, not autonomous execution, automatic memory search, or an external service. No personal conversations are shipped.

The configured HTTP deadline bounds the complete local response, not just socket inactivity. Slow headers and bodies time out; the client closes its connection. Server-side cancellation is not guaranteed.
