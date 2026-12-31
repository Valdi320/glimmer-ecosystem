"""Bounded deterministic retrieval from the canonical local session store."""
import hashlib
import os
import re
import unicodedata
from .session_store import Store, session_id, ID
from .session_text import plain
from .router import contains_secret
from .memory_view import history_view, topic_map

MAX_SESSIONS = 128
MAX_ENTRIES = 1024
MAX_BYTES = 8 * 1024 * 1024
MAX_QUERY = 240
MAX_HITS = 50
WORD = re.compile(r"[\w-]+")
REF = re.compile(r"([0-9a-f]{32}):(0|[1-9][0-9]{0,6})\Z")


def fold(text):
    """Match original normalization while retaining source character positions."""
    pieces, positions = [], []
    for i, original in enumerate(text):
        value = "".join(c for c in unicodedata.normalize("NFKD", original.casefold())
                        if not unicodedata.combining(c))
        pieces.append(value)
        positions.extend([i] * len(value))
    return "".join(pieces), positions


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def query_matcher(query, exact):
    if not isinstance(query, str) or not query.strip() or len(query) > MAX_QUERY or contains_secret(query):
        raise ValueError("Invalid or potentially sensitive search query.")
    normalized = plain(query.strip())
    if not normalized:
        raise ValueError("Empty normalized query.")
    tokens = tuple(dict.fromkeys(WORD.findall(normalized)))
    if not tokens or len(tokens) > 18:
        raise ValueError("Search requires one to eighteen distinct words.")
    if exact:
        # Literal accent/case-insensitive phrase; do not match an ID prefix.
        begin = r"(?<![\w-])" if WORD.match(normalized) else ""
        end = r"(?![\w-])" if re.search(r"[\w-]\Z", normalized) else ""
        pattern = re.compile(begin + re.escape(normalized) + end)
        def match(text):
            m = pattern.search(text)
            return m.span() if m else None
    else:
        def match(text):
            found = {}
            for m in WORD.finditer(text):
                if m[0] in tokens:
                    found.setdefault(m[0], m.span())
            if len(found) != len(tokens):
                return None
            return min(a for a,b in found.values()), max(b for a,b in found.values())
    return match


def identifiers(parent):
    found = []
    with os.scandir(parent) as entries:
        for i, entry in enumerate(entries):
            if i >= MAX_ENTRIES:
                raise ValueError("Store entry limit exceeded; choose one explicit session.")
            name = entry.name
            if name.endswith(".json") and ID.fullmatch(name[:-5]):
                found.append(name[:-5])
                if len(found) > MAX_SESSIONS:
                    raise ValueError("Global session limit exceeded; choose one explicit session.")
    return sorted(found)


def make_hit(sid, ordinal, role, text, span, positions, updated):
    start = positions[span[0]]
    end = positions[span[1]-1]+1
    # Include any decomposed trailing accent in a displayed literal match.
    while end < len(text) and unicodedata.combining(text[end]):
        end += 1
    left = max(0, start - 100)
    right = min(len(text), left + 600)
    return {
        "ref": f"{sid}:{ordinal}", "sha256": digest(text), "role": role,
        "updated_session": updated,
        "excerpt": text[left:right], "excerpt_start": left,
        "complete_message": left == 0 and right == len(text),
        "all_matches_in_excerpt": start >= left and end <= right,
        "match_span": [start, end],
    }


def search(store, query, *, session=None, all_sessions=False, exact=False,
           role=None, limit=20):
    if (session is None) == (not all_sessions):
        raise ValueError("Choose exactly one explicit session or all sessions.")
    if role not in (None, "user", "assistant") or type(limit) is not int or not 1 <= limit <= MAX_HITS:
        raise ValueError("Invalid result limit or role.")
    match = query_matcher(query, exact)
    rows, invalid = [], []
    total_bytes = count = 0
    with store.lock() as parent:
        ids = identifiers(parent) if all_sessions else [session_id(session)]
        for sid in ids:
            try:
                record, raw = store.read_at(parent, sid)
            except (ValueError, OSError, UnicodeError, OverflowError):
                invalid.append(sid)
                continue
            total_bytes += len(raw)
            if total_bytes > MAX_BYTES:
                raise ValueError("Global byte limit exceeded; choose one explicit session.")
            for ordinal, msg in enumerate(history_view(record["messages"])):
                text = msg["content"]
                if text is None or (role is not None and role != msg["role"]):
                    continue
                normalized, positions = fold(text)
                span = match(normalized)
                if span:
                    count += 1
                    hit = make_hit(sid, ordinal, msg["role"], text, span, positions, record["updated"])
                    # Explicit recency ordering, not relevance or a prediction.
                    rows.append(hit)
                    rows.sort(key=lambda hit: (hit["updated_session"], hit["ref"].split(":")[0],
                                               int(hit["ref"].split(":")[1])), reverse=True)
                    if len(rows) > limit:
                        rows.pop()
    return {"hits": rows, "matches_in_valid_sessions": count, "limited": count > len(rows),
            "invalid_sessions": invalid, "complete_scan": not invalid,
            "match": "normalized_literal" if exact else "all_normalized_words",
            "ordering": "session updated descending, ID descending, ordinal descending"}


def source(store, reference, expected_sha, *, start=0, length=1600):
    m = REF.fullmatch(reference) if isinstance(reference,str) else None
    if not m or not isinstance(expected_sha,str) or not re.fullmatch(r"[0-9a-f]{64}",expected_sha):
        raise ValueError("Valid ID:ordinal and SHA-256 reference required.")
    if type(start) is not int or type(length) is not int or start < 0 or not 1 <= length <= 2000:
        raise ValueError("Invalid source page.")
    sid, ordinal = m[1], int(m[2])
    with store.lock() as parent:
        record, _ = store.read_at(parent, sid)
        visible = history_view(record["messages"])
        if ordinal >= len(visible):
            raise ValueError("Unknown source.")
        msg = visible[ordinal]
        text = msg["content"]
        if text is None or digest(text) != expected_sha or start >= len(text):
            raise ValueError("Source unavailable, filtered, or changed.")
        end = min(start+length,len(text))
        return {"ref":reference, "sha256":expected_sha, "role":msg["role"],
                "text":text[start:end], "start":start, "next":end if end < len(text) else None}


def topics(store, session):
    sid = session_id(session)
    with store.lock() as parent:
        record,_ = store.read_at(parent,sid)
        visible=history_view(record["messages"])
        mapping=topic_map(record["messages"],[m["content"] for m in visible])
        groups={}
        for ordinal, group in mapping.items():
            first=group["index"]
            msg=visible[first]["content"]
            if msg is None:  # defend the original helper's contract
                continue
            row=groups.setdefault(first, {"ref":f"{sid}:{first}", "sha256":digest(msg),
                                         "label":"".join(c if c.isprintable() else " " for c in group["label"]),
                                         "user_turns":[]})
            row["user_turns"].append(ordinal)
        return {"topics":list(groups.values()), "method":"lexical grouping of visible user questions, not inferred decisions"}
