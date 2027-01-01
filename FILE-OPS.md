# Reviewed local file operations (RC102)

Create one directory or copy a file without overwriting, without arbitrary shell commands. Choose exact dedicated owner-controlled roots and relative paths. The preview does not create, copy, delete or move anything. No network or model receives file contents. Only user-approved local filesystem operations occur.

Example (replace the paths with your own dedicated directories):

```sh
glimmer file-ops preview <<'JSON'
{"action":"copy","source_root":"/path/owned/source","source":"sample.txt","destination_root":"/path/owned/destination","destination":"sample-copy.txt"}
JSON
```

Review the source identity, exact SHA-256, byte count, source/destination roots and their parent identities, destination nonexistence and the approval token. Repeat the same exact JSON with `glimmer file-ops apply --approve EXACT_DIGEST --confirm-write`. Changes require a fresh preview. No overwrite, bulk operation, hidden/sensitive path, symlink, hardlink, unsupported extended metadata, unusual source modes or nested mount. Source files are limited to 32 MiB to bound memory. Content never leaves selected local roots; the known text secret check is a precaution, not a DLP guarantee.

- `copy`: stages an anonymous file descriptor with Linux `O_TMPFILE`, verifies its complete bytes, atomically links that same open inode without replacing any destination, and rechecks the result. Unsupported filesystems are refused; there is no mutable named-stage fallback. The copied file is private mode 0600; only contents are preserved, not original file metadata. The tool does not delete the source.
- `move`: intentionally refused, including within one filesystem. Linux rename is atomic but not conditional on an exact source inode; a concurrent path substitution can move an unapproved file. Use verified copy and manage the source separately.
- `mkdir`: use only `action`, `destination_root` and `destination`; parent must already exist. Creates one new mode-0700 directory and never overwrites or recursively creates a tree.

Operations are descriptor-anchored and handle observable changes; they are not a compare-and-swap against malicious processes with the same OS identity. No automatic retries after ambiguous effects. For real deployments, protect the selected directories against concurrent non-cooperating writers and preserve backups.

Cloud Debian tests cover exact anonymous-inode publication, no overwrite, stale source/destination parents, symlinks/hardlinks, two racing local copies, source substitution and destination creation at publication, failed publication without a named stage, true cross-filesystem copy, and explicit move refusal. Linux/filesystem compatibility is not universal.
