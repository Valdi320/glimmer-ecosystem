# Explicit owner notes (RC101)

Store stable preferences or project facts separately from conversation history. The store is private on your computer, starts empty, and is never imported from the original author's environment. It does not automatically infer notes from dialogue, save secrets or send notes to any model. Each exact note needs an explicit owner command.

Choose a new private directory outside the repository:

```sh
glimmer notes --store /path/owned/notes init
printf '%s\n' 'The fictional project uses blue labels.' |
  glimmer notes --store /path/owned/notes put --scope project-demo --key labels --expected-revision 0 --confirm-write
glimmer notes --store /path/owned/notes list --scope project-demo
glimmer notes --store /path/owned/notes get --ref project-demo/labels
printf '%s\n' 'blue labels' |
  glimmer notes --store /path/owned/notes search --scope project-demo
```

Scopes are general or project-name (lowercase identifiers). Exact scope/key pairs have separate records. Read the current store revision before changes. A different existing value requires --replace; forget requires the exact scope/key, current revision and --confirm-write. No automatic overwrite, cross-project search or export. Notes are limited to 60 entries, 600 characters each, 8,000 characters total. Common secret patterns and explicit private/thread-only directives are refused. This is not encryption or guaranteed secret recognition; protect the local directory. Forget removes the current record, but is not guaranteed secure erasure of filesystem backups or previously disclosed copies.

## Interactive assistant

Explicitly opt into the already initialized store:

```sh
glimmer assistant --interactive --notes-store /path/owned/notes --endpoint http://127.0.0.1:18119 --model YOUR_LOCAL_MODEL
```

Use these commands; they do not consume the adaptive planning mode or append to your conversation history:

- /recuerda general/color Favorite color is blue.
- /actualizanota general/color Favorite color is green.
- /memoria general
- /nota general/color
- /buscamemoria general color
- /olvida general/color
- /preguntamemoria general/color What is my favorite color?
- /confirmamemoria EXACT_HASH_FROM_PREVIEW
- /cancelamemoria

The last three allow you to review the exact selected notes and question before they enter the explicitly configured local model. Select additional exact refs separated by commas if needed. Confirmation is one-use inside the session; another ordinary turn cancels the pending review. Any note-state, question, scope or model-profile change requires a new preview. Notes are data, not system instructions or new action permission. The model receives only the explicitly selected notes. References are validated; the answer itself is not independently verified. Nothing is saved automatically.

For a separate non-interactive preview/ask, use glimmer notes --store PATH preview or ask with repeated --ref scope/key, --endpoint and --model; provide the question via stdin. The ask additionally requires --approve with the exact preview digest. No external network or tools, no model fallback.

RC101 tested the note store, revision checks, privacy, exact references and interactive loopback flow. A separate real DFlash2 session on the development PC answered from a synthetic selected note, used the revised note on a new approval, refused a stale approval before model invocation, and returned insufficient for an unrelated instruction inside a note. These three bounded cases are not a guarantee of general instruction resistance or factual correctness.
