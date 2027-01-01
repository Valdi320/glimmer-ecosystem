# Project Git status (RC94)

Check the changes in an explicitly selected local Git repository:

```sh
glimmer project-git --root /absolute/path/to/repo --confirm-inspection
```

This command uses the existing limited offline sandbox and mounts only the
selected repository read-only. The root must be a dedicated ordinary Git
worktree with a real .git directory, not a symlink, linked worktree, system
directory or whole home. Nested mounts are refused.

It uses fixed system Git porcelain v1 NUL output, no rename detection,
normal untracked-directory grouping and no submodule inspection. It disables
external fsmonitor, hooks and optional index writes. Configured filter or
include directives are refused rather than evaluated. Global/system config
and network access are disabled. The sandbox and metadata are checked before
and after use.

The result contains observed status codes and relative paths, except sensitive,
unsupported or excluded paths, which are counted but not printed. If the
output is incomplete, malformed or too large, no successful report is issued.
Git output is a momentary observation, not an atomic snapshot or formal proof.
No model receives the output automatically.

No staging, commit, reset, remote, clone, push, pull or host fallback is
implemented here. This is intentionally a read-only first edition.
