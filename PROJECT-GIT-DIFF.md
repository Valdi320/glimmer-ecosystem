# Review one Git file (RC100)

Use this command to inspect actual staged and unstaged text changes in one explicitly selected ordinary local Git worktree. It is not a modification, commit, push or model tool.

```sh
glimmer project-git-diff --root /absolute/path/to/repo --path src/main.rs --confirm-inspection
```

The root is a dedicated local worktree with a real .git directory and existing HEAD commit. The path is exactly one supported source/text file, not a pathspec or wildcard. Staged and unstaged views are separate:

- HEAD -> index (staged): read checked raw Git blobs by exact object IDs.
- index -> working file (unstaged): read the selected real file through anchored directory descriptors, refusing links.
- Each side reports existence, ordinary file mode, byte count and SHA-256. A JSON array of unified-diff lines preserves the original LF or missing final LF. Mode-only and empty-file changes are also represented by the metadata and the different flag.

Git runs inside the existing read-only offline sandbox; no external diff driver, text conversion, rename detection, smudge filters, host fallback or network. Configured filter/include/promisor settings, alternate object stores, linked worktrees, conflicts, symlinks, hardlinks, binary or sensitive text, unsupported paths and oversized inputs are refused. The raw Git blob hash is checked independently. The selected HEAD commit, index, working bytes and root identity are rechecked before a result is emitted.

The limits are 24,000 bytes per text file, 2,000 lines, 4,096 characters per line and 48,000 bytes combined diff. The comparison is raw text (no normalization or Git filter conversion), not an atomic repository snapshot; concurrent modifications can be refused, and other processes could still change files afterwards. Do not select private content you do not want to read. The sensitive-text filter is a precaution, not a guarantee of detecting all confidential data. Nothing is transmitted to a model automatically.

The RC100 tests use real disposable repositories for staged plus unstaged changes, clean, untracked, deleted, exact special-character path, invalid input, changed source during observation, and negative controls. Original project and Git index are not altered.
