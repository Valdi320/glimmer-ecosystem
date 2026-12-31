"""One-file, operator-approved project text replacement or creation; no model or tools."""
import argparse
import contextlib
import difflib
import fcntl
import hashlib
import hmac
import json
import os
import re
import sys
import unicodedata

from . import project_capabilities as caps, secure_files
from .router import contains_secret

MAX_FILE = 65536
MAX_LINES = 1000
MAX_LINE = 4096
MAX_DIFF = 32768
SHA = re.compile(r"[a-f0-9]{64}\Z")

def sha(data):
    return hashlib.sha256(data).hexdigest()

def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")

def validate_text(raw):
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_FILE:
        raise ValueError("Nonempty text file within byte limit required.")
    value = raw.decode("utf-8", "strict")
    if (contains_secret(value) or any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp")
            and c not in "\r\n\t" for c in value) or "\r" in value.replace("\r\n", "")):
        raise ValueError("Sensitive or unsupported text.")
    lines = value.splitlines(keepends=True)
    if len(lines) > MAX_LINES or any(len(line) > MAX_LINE for line in lines):
        raise ValueError("Text line limit exceeded.")
    return value, lines

def check_directory(fd):
    st = os.fstat(fd)
    if st.st_uid != os.getuid() or st.st_mode & 0o022:
        raise ValueError("Project directories must be user-owned and not group/world writable.")
    return [*caps.inode(st), st.st_uid, st.st_gid, st.st_mode]

@contextlib.contextmanager
def target_scope(root, path):
    root_path = caps.root_path(root)
    parts = caps.rel(path)
    if not caps.source_extension(parts[-1]):
        raise ValueError("Only permitted source/text types.")
    with secure_files.directory_fd(root_path) as root_fd, contextlib.ExitStack() as stack:
        root_id = check_directory(root_fd)
        fd = root_fd
        chain = [root_id]
        for part in parts[:-1]:
            fd = stack.enter_context(caps.relative_dir(fd, (part,)))
            chain.append(check_directory(fd))
        # One lock for all cooperating writers to this parent. No lock file.
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        def verify():
            with secure_files.directory_fd(root_path) as current, contextlib.ExitStack() as checks:
                identities = [check_directory(current)]
                for part in parts[:-1]:
                    current = checks.enter_context(caps.relative_dir(current, (part,)))
                    identities.append(check_directory(current))
                if identities != chain:
                    raise ValueError("Project directory identity changed; review again.")
        verify()
        try:
            yield fd, parts[-1], chain, verify
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)

def proposal(root, path, after, parent, name, chain, *, expected_sha=None, rollback=False):
    if type(rollback) is not bool or (expected_sha is not None and
            (not isinstance(expected_sha, str) or not SHA.fullmatch(expected_sha))):
        raise ValueError("Invalid expected hash.")
    if rollback and expected_sha is None:
        raise ValueError("Rollback requires explicit current hash and original bytes.")
    before, st, label = secure_files.patch_read_at(parent, name, MAX_FILE)
    before_text, old_lines = validate_text(before)
    after_text, new_lines = validate_text(after)
    before_sha, after_sha = sha(before), sha(after)
    if before_sha == after_sha or (expected_sha is not None and expected_sha != before_sha):
        raise ValueError("No change or expected current content differs.")
    diff = list(difflib.unified_diff(old_lines, new_lines, fromfile="before/"+path, tofile="after/"+path, n=3))
    if len(canonical(diff)) > MAX_DIFF:
        raise ValueError("Complete diff exceeds limit; split into smaller reviewed edits.")
    report = {"operation": "rollback" if rollback else "replace",
              "root": root, "path": path, "before_sha256": before_sha,
              "after_sha256": after_sha, "before_bytes": len(before), "after_bytes": len(after),
              "before_final_newline": before_text.endswith("\n"), "after_final_newline": after_text.endswith("\n"),
              "mode": oct(st.st_mode & 0o777), "diff_lines": diff}
    binding = {"version": 1, "proposal": report, "directory_chain": chain,
               "file_identity": secure_files.patch_identity(st),
               "label_sha256": sha(label) if label is not None else None,
               "expected_sha": expected_sha}
    return dict(report, approve_sha=sha(canonical(binding))), before, st, label

def creation_proposal(root, path, after, parent, name, chain):
    secure_files.patch_require_absent(parent, name)
    content, lines = validate_text(after)
    # Display exact full new content as diff; refuse to truncate the preview.
    diff = list(difflib.unified_diff([], lines, fromfile="/dev/null", tofile="after/"+path, n=3))
    if len(canonical(diff)) > MAX_DIFF:
        raise ValueError("Complete creation preview exceeds limit.")
    ps = os.fstat(parent)
    gid = ps.st_gid if ps.st_mode & 0o2000 else os.getegid()
    report = {"operation": "create", "root": root, "path": path,
              "before_sha256": None, "after_sha256": sha(after),
              "before_bytes": None, "after_bytes": len(after),
              "after_final_newline": content.endswith("\n"), "mode": "0o600",
              "uid": os.getuid(), "gid": gid, "label_policy": "filesystem inherited SELinux only",
              "diff_lines": diff}
    binding = {"version": 1, "proposal": report, "directory_chain": chain,
               "destination_required_absent": True}
    return dict(report, approve_sha=sha(canonical(binding))), gid


def creation_options(options):
    if set(options) - {"expected_sha", "rollback"} or options.get("expected_sha") is not None or options.get("rollback", False) is not False:
        raise ValueError("Creation cannot be combined with replacement or rollback options.")


def preview(root, path, after, *, create=False, **options):
    with target_scope(root, path) as (parent, name, chain, verify):
        if type(create) is not bool:
            raise ValueError("Invalid creation option.")
        if create:
            creation_options(options)
            result, _ = creation_proposal(root, path, after, parent, name, chain)
        else:
            result, _, _, _ = proposal(root, path, after, parent, name, chain, **options)
        verify()
        return result

def apply(root, path, after, approve_sha, *, create=False, **options):
    if not isinstance(approve_sha, str) or not SHA.fullmatch(approve_sha):
        raise ValueError("Explicit preview approval hash required.")
    with target_scope(root, path) as (parent, name, chain, verify):
        if type(create) is not bool:
            raise ValueError("Invalid creation option.")
        if create:
            creation_options(options)
            result, gid = creation_proposal(root, path, after, parent, name, chain)
            if not hmac.compare_digest(result["approve_sha"], approve_sha):
                raise ValueError("Approval mismatch; review fresh preview.")
            label = secure_files.patch_create_at(parent, name, after, gid, MAX_FILE, verify)
            return {"status": "verified_created", "operation": "create", "path": path,
                    "before_sha256": None, "after_sha256": result["after_sha256"],
                    "approve_sha": approve_sha, "mode": "0o600", "uid": result["uid"], "gid": gid,
                    "label_sha256": sha(label) if label is not None else None}
        result, before, st, label = proposal(root, path, after, parent, name, chain, **options)
        if not hmac.compare_digest(result["approve_sha"], approve_sha):
            raise ValueError("Approval mismatch; review fresh preview.")
        secure_files.patch_replace_at(parent, name, before, after, st, label, MAX_FILE, verify)
        return {"status": "verified_replaced", "operation": result["operation"], "path": path,
                "before_sha256": result["before_sha256"], "after_sha256": result["after_sha256"],
                "approve_sha": approve_sha, "backup_created": False}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preview", "apply"))
    parser.add_argument("--root", required=True, help="Explicit absolute project directory.")
    parser.add_argument("--file", required=True, help="Exact relative text file (existing for replace; absent for explicit create).")
    parser.add_argument("--create", action="store_true", help="Create one absent file; never overwrite.")
    parser.add_argument("--expect-sha", help="Optional current hash; mandatory for rollback.")
    parser.add_argument("--rollback", action="store_true", help="Reverse proposal; original bytes on stdin.")
    parser.add_argument("--approve-sha", help="Exact hash from independently reviewed preview.")
    args = parser.parse_args(argv)
    try:
        if (args.action == "apply") != (args.approve_sha is not None):
            raise ValueError("Preview/apply approval mismatch.")
        after = sys.stdin.buffer.read(MAX_FILE+1)
        options = {"expected_sha": args.expect_sha, "rollback": args.rollback, "create": args.create}
        result = (preview(args.root, args.file, after, **options) if args.action == "preview"
                  else apply(args.root, args.file, after, args.approve_sha, **options))
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except (ValueError, OSError, UnicodeError, OverflowError, TypeError):
        print("Patch refused or outcome not verified. Inspect the target before retrying.", file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
