"""Portable, private, explicitly selected local conversation store.

Adapted from the installed session module's canonical JSON, strict ID,
append-only transcript and atomic publication rules. No production paths.
"""
import contextlib
import fcntl
import json
import math
import os
import pathlib
import re
import stat
import time
import uuid

from . import secure_files
from .model_profiles import parse_arguments

# Matches the existing FD-based replace primitive's safe limit.
LIMIT = 250_000
ID = re.compile(r"[0-9a-f]{32}\Z")


def session_id(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError("Invalid session ID.")
    return value


def transcript(messages):
    """Only plain dialogue is persisted. Never store system/tool metadata."""
    if not isinstance(messages, list) or not messages:
        raise ValueError("Dialogue must be a nonempty list.")
    result = []
    for msg in messages:
        if not isinstance(msg, dict) or set(msg) != {"role", "content"}:
            raise ValueError("Only role and content are supported.")
        if msg["role"] not in ("user", "assistant") or not isinstance(msg["content"], str):
            raise ValueError("Only user/assistant text is supported.")
        msg["content"].encode("utf-8")
        result.append(dict(msg))
    if not any(msg["role"] == "user" for msg in result):
        raise ValueError("At least one user message is required.")
    return result


def pack(record):
    data = json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(data) > LIMIT:
        raise ValueError("Session exceeds size limit; original preserved.")
    return data


def record_from(raw, expected=None):
    if len(raw) > LIMIT:
        raise ValueError("Session exceeds size limit.")
    obj = parse_arguments(raw.decode("utf-8"))
    if set(obj) != {"format", "id", "created", "updated", "messages"} or type(obj["format"]) is not int or obj["format"] != 1:
        raise ValueError("Unsupported session format.")
    sid = session_id(obj["id"])
    if expected is not None and sid != expected:
        raise ValueError("Session ID mismatch.")
    for key in ("created", "updated"):
        val = obj[key]
        if type(val) not in (int, float) or not math.isfinite(val) or not 0 <= val <= 253402300799:
            raise ValueError("Invalid session time.")
    if obj["created"] > obj["updated"]:
        raise ValueError("Invalid time order.")
    obj["messages"] = transcript(obj["messages"])
    return obj


class Store:
    """Caller chooses a dedicated mode-0700 directory. No auto-discovery."""
    def __init__(self, path):
        self.path = pathlib.Path(path).absolute()

    def initialize(self):
        secure_files.mkdir(self.path)  # refuses existing path
        with self.lock():
            pass

    @contextlib.contextmanager
    def lock(self):
        # Reuse the directory traversal guard; validate private ownership,
        # then serialize cooperating writers using a private lock file.
        with secure_files.directory_fd(self.path) as parent:
            st = os.fstat(parent)
            if st.st_uid != os.getuid() or st.st_mode & 0o077:
                raise ValueError("Store must be private and user-owned.")
            fd = os.open(".session.lock", os.O_RDWR | os.O_CREAT |
                         os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=parent)
            try:
                st = os.fstat(fd)
                if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or
                    st.st_uid != os.getuid() or st.st_mode & 0o077):
                    raise ValueError("Unsafe session lock.")
                fcntl.flock(fd, fcntl.LOCK_EX)
                # Refuse stale/replaced directory or lock.
                current = os.stat(".session.lock", dir_fd=parent, follow_symlinks=False)
                if (st.st_dev, st.st_ino) != (current.st_dev, current.st_ino):
                    raise ValueError("Session lock changed.")
                with secure_files.directory_fd(self.path) as check:
                    a, b = os.fstat(parent), os.fstat(check)
                    if (a.st_dev, a.st_ino) != (b.st_dev, b.st_ino):
                        raise ValueError("Store directory changed.")
                yield parent
            finally:
                os.close(fd)

    def filename(self, sid, previous=False):
        return session_id(sid) + (".previous.json" if previous else ".json")

    def read_at(self, parent, sid, previous=False):
        name = self.filename(sid, previous)
        raw, st = secure_files.read_at(parent, name, LIMIT, private=True, with_stat=True)
        if st.st_nlink != 1:
            raise ValueError("Hardlinked session refused.")
        return record_from(raw, sid), raw

    def get(self, sid):
        with self.lock() as parent:
            return self.read_at(parent, sid)[0]

    def _create(self, messages, sid=None):
        sid = session_id(sid) if sid is not None else uuid.uuid4().hex
        now = time.time()
        record = {"format": 1, "id": sid, "created": now, "updated": now,
                  "messages": transcript(messages)}
        secure_files.write_new(self.path / self.filename(sid), pack(record))
        return record

    def create(self, messages):
        with self.lock():
            return self._create(messages)

    def append(self, sid, messages, expected_count):
        addition = list(messages)
        if not addition or type(expected_count) is not int or expected_count < 1:
            raise ValueError("Explicit positive expected message count and nonempty append required.")
        with self.lock() as parent:
            prior, old = self.read_at(parent, sid)
            if len(prior["messages"]) != expected_count:
                raise ValueError("Session changed; read it again before appending.")
            record = dict(prior, updated=max(prior["updated"], time.time()),
                          messages=transcript(prior["messages"] + addition))
            new = pack(record)
            backup = self.path / self.filename(sid, previous=True)
            try:
                _, b_old = self.read_at(parent, sid, previous=True)
            except FileNotFoundError:
                secure_files.write_new(backup, old)
            else:
                secure_files.replace(backup, b_old, old)
            secure_files.replace(self.path / self.filename(sid), old, new)
            return record

    def inspect(self):
        """Report valid and invalid IDs without exposing dialogue contents."""
        rows, invalid = [], []
        with self.lock() as parent, os.scandir(parent) as entries:
            for entry in entries:
                if not entry.name.endswith(".json") or not ID.fullmatch(entry.name[:-5]):
                    continue
                sid = entry.name[:-5]
                try:
                    record, _ = self.read_at(parent, sid)
                    rows.append({"id": sid, "updated": record["updated"],
                                 "count": len(record["messages"])})
                except (ValueError, OSError, UnicodeError, OverflowError):
                    invalid.append(sid)
        return {"sessions": sorted(rows, key=lambda x: (x["updated"], x["id"]), reverse=True),
                "invalid": sorted(invalid)}

    def recover_previous(self, sid):
        """Copy the validated previous revision into a new independent ID.
        Never overwrite or silently replace the possibly corrupt original.
        """
        with self.lock() as parent:
            old, _ = self.read_at(parent, sid, previous=True)
            return self._create(old["messages"])

    def import_legacy(self, path):
        """Explicit one-file migration; original remains intact. No discovery.
        Excludes system messages and all old metadata; unsupported message
        shapes fail rather than losing part of the user dialogue.
        """
        source = pathlib.Path(path).absolute()
        with secure_files.directory_fd(source.parent) as parent:
            raw = secure_files.read_at(parent, source.name, LIMIT, private=True)
        obj = parse_arguments(raw.decode("utf-8"))
        if not isinstance(obj.get("messages"), list):
            raise ValueError("Expected one legacy session object.")
        messages = []
        for msg in obj["messages"]:
            if not isinstance(msg, dict) or msg.get("role") not in ("user", "assistant", "system"):
                raise ValueError("Unsupported legacy message.")
            if msg["role"] == "system":
                continue
            if not isinstance(msg.get("content"), str):
                raise ValueError("Legacy non-text dialogue cannot migrate losslessly.")
            messages.append({"role": msg["role"], "content": msg["content"]})
        return self.create(messages)
