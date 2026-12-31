"""Save a reviewed guided-code result using guarded single-file operations."""
import argparse
import hashlib
import hmac
import json
import pathlib
import sys

from . import guided_code, languages, model_profiles, project_patch
from .router import contains_secret

MAX_RESULT = 300000
SUPPORTED_QA = {"python", "c", "cpp", "rust", "javascript", "typescript", "go"}
# Reuse the patch module's existing permitted extensions without expanding
# write permissions. A neutral .txt copy is possible for any bundled guide.
SOURCE_SUFFIX = {"python": {".py"}, "rust": {".rs"}, "c": {".c"}, "cpp": {".cpp"},
                 "csharp": {".cs"}, "go": {".go"}, "javascript": {".js", ".jsx"},
                 "typescript": {".ts", ".tsx"}, "lua": {".lua"}, "sql-sqlite": {".sql"}}
RESULT_FIELDS = {"status", "guide_id", "guide_sha256", "qa_mode", "oracle_cases",
                 "oracle_sha256", "attempts", "candidate"}
REASONS = {"unverified_draft": "No code was executed; behavior not verified.",
           "compile_only_pass": "Compilation only; behavior not verified."}

def exact(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError("Invalid guided result fields.")

def valid_sha(value):
    return isinstance(value, str) and guided_code.HEX.fullmatch(value) is not None

def phase_ok(step):
    return step["returncode"] == 0 and not step["timeout"] and not step["output_incomplete"]

def check_attempt(attempt, index, mode, count, final):
    if not isinstance(attempt, dict) or type(attempt.get("attempt")) is not int or attempt["attempt"] != index:
        raise ValueError("Invalid or nonsequential attempt index.")
    status = attempt.get("status")
    if status == "invalid_model_proposal":
        exact(attempt, ("attempt", "status"))
        if final:
            raise ValueError("Incomplete final proposal.")
        return None
    if not valid_sha(attempt.get("source_sha256")):
        raise ValueError("Invalid attempt source hash.")
    if mode == "none":
        exact(attempt, ("attempt", "status", "source_sha256"))
        if status != "unverified_draft" or not final:
            raise ValueError("Invalid draft attempt.")
        return attempt["source_sha256"]
    exact(attempt, ("attempt", "status", "source_sha256", "cases", "phase_status"))
    phases, cases = attempt["phase_status"], attempt["cases"]
    if not isinstance(phases, list) or not isinstance(cases, list):
        raise ValueError("Invalid QA receipt.")
    for step in phases:
        exact(step, ("phase", "returncode", "timeout", "output_incomplete"))
        if (type(step["returncode"]) is not int or type(step["timeout"]) is not bool or
                type(step["output_incomplete"]) is not bool or not isinstance(step["phase"], str)):
            raise ValueError("Invalid QA phase.")
    if len(phases) < 2 or [s["phase"] for s in phases[:2]] != ["sandbox_preflight", "compile"] or not phase_ok(phases[0]):
        raise ValueError("Missing successful preflight.")
    compiler_ok = phase_ok(phases[1])
    if status == "compile_error_or_infrastructure_failure":
        if final or compiler_ok or len(phases) != 2 or cases:
            raise ValueError("Inconsistent compile failure.")
    elif status == "compile_pass":
        if not final or mode != "compile" or not compiler_ok or len(phases) != 2 or cases:
            raise ValueError("Inconsistent compile receipt.")
    elif status in ("tests_pass", "test_failure_or_infrastructure_failure"):
        if (mode != "test" or not compiler_ok or len(phases) != count+2 or
                len(cases) != count or [s["phase"] for s in phases[2:]] != ["case_"+str(i) for i in range(1, count+1)]):
            raise ValueError("Inconsistent case receipt.")
        for i, (case, step) in enumerate(zip(cases, phases[2:]), 1):
            exact(case, ("case", "passed"))
            if type(case["case"]) is not int or case["case"] != i or type(case["passed"]) is not bool:
                raise ValueError("Invalid case record.")
            if case["passed"] and not phase_ok(step):
                raise ValueError("Passing case with failed phase.")
        passing = all(c["passed"] for c in cases)
        if (status == "tests_pass") != passing or passing != final:
            raise ValueError("Inconsistent final QA status.")
    else:
        raise ValueError("Unsupported or incomplete QA receipt.")
    return attempt["source_sha256"]

def validate_result(raw, *, allow_draft=False):
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_RESULT or type(allow_draft) is not bool:
        raise ValueError("Bounded guided-code result required.")
    obj = model_profiles.parse_arguments(raw.decode("utf-8"))
    status = obj.get("status")
    if status not in ("unverified_draft", "compile_only_pass", "user_cases_pass"):
        raise ValueError("Incomplete or unsupported guided-code result.")
    exact(obj, RESULT_FIELDS | ({"reason"} if status in REASONS else set()))
    if status in REASONS and obj["reason"] != REASONS[status]:
        raise ValueError("Unexpected status note.")
    if allow_draft != (status == "unverified_draft"):
        raise ValueError("A draft requires explicit draft acknowledgement; passing results use normal mode.")
    guide_id = languages.ident(obj["guide_id"])
    guide = languages.load_bundle().get(guide_id)
    if guide is None or not valid_sha(obj["guide_sha256"]) or languages.digest(guide) != obj["guide_sha256"]:
        raise ValueError("Unknown or changed bundled guide digest.")
    mode = obj["qa_mode"]
    expected_mode = {"unverified_draft": "none", "compile_only_pass": "compile", "user_cases_pass": "test"}[status]
    if mode != expected_mode or (mode != "none" and guide_id not in SUPPORTED_QA):
        raise ValueError("QA mode/status/language mismatch.")
    count = obj["oracle_cases"]
    if (type(count) is not int or not 0 <= count <= guided_code.MAX_CASES or
            (mode == "compile" and count != 0) or (mode == "test" and count == 0) or
            (count == 0 and obj["oracle_sha256"] is not None) or
            (count != 0 and not valid_sha(obj["oracle_sha256"]))):
        raise ValueError("Invalid oracle scope/digest.")
    candidate = obj["candidate"]
    exact(candidate, ("language", "source", "explanation", "source_sha256"))
    # Reuse the producer's exact proposal contract, rather than inventing a
    # separate source validator. The independent patch validator runs as well.
    regenerated = guided_code.proposal(guided_code.canonical({k: candidate[k] for k in ("language", "source", "explanation")}).decode("utf-8"), guide_id)
    if regenerated != candidate:
        raise ValueError("Candidate source or hash differs.")
    source = candidate["source"].encode("utf-8")
    project_patch.validate_text(source)
    if contains_secret(candidate["explanation"]):
        raise ValueError("Potentially sensitive explanation.")
    attempts = obj["attempts"]
    if not isinstance(attempts, list) or not 1 <= len(attempts) <= guided_code.MAX_REPAIRS+1:
        raise ValueError("Invalid attempt limit.")
    seen = set()
    for i, attempt in enumerate(attempts, 1):
        digest = check_attempt(attempt, i, mode, count, i == len(attempts))
        if digest is not None:
            if digest in seen:
                raise ValueError("Repeated source digest.")
            seen.add(digest)
    last = attempts[-1]
    expected_last = {"unverified_draft": "unverified_draft", "compile_only_pass": "compile_pass", "user_cases_pass": "tests_pass"}[status]
    if last["status"] != expected_last or last.get("source_sha256") != candidate["source_sha256"]:
        raise ValueError("Final receipt does not identify this source.")
    # All receipts came from operator-provided JSON: shape and identity checks
    # do not independently establish that a compiler or user oracle ran.
    return source, {"reported_status": status, "guide_id": guide_id,
                    "guide_sha256": obj["guide_sha256"], "qa_mode": mode,
                    "reported_oracle_cases": count, "oracle_sha256": obj["oracle_sha256"],
                    "attempts": len(attempts), "source_sha256": candidate["source_sha256"],
                    "result_sha256": hashlib.sha256(raw).hexdigest(),
                    "qa_independently_verified_by_save": False,
                    "note": "Provided result is structurally checked, not authenticated. No QA is executed here."}

def _prepare(raw, root, path, *, create, allow_draft=False, expected_sha=None):
    if type(create) is not bool:
        raise ValueError("Choose exact create or replace operation.")
    source, evidence = validate_result(raw, allow_draft=allow_draft)
    suffix = pathlib.PurePosixPath(path).suffix.lower()
    if suffix != ".txt" and suffix not in SOURCE_SUFFIX.get(evidence["guide_id"], set()):
        raise ValueError("Destination extension does not match the guide; use .txt for a neutral copy.")
    proposal = project_patch.preview(root, path, source, create=create, expected_sha=expected_sha)
    binding = {"version": 1, "guided_result": evidence, "file_proposal": proposal,
               "allow_draft": allow_draft, "create": create, "expected_sha": expected_sha}
    review = {"guided_result": evidence,
              "file_proposal": {k: v for k, v in proposal.items() if k != "approve_sha"},
              "approve_sha": project_patch.sha(project_patch.canonical(binding))}
    return review, proposal["approve_sha"], source

def preview(raw, root, path, *, create, allow_draft=False, expected_sha=None):
    review, _, _ = _prepare(raw, root, path, create=create, allow_draft=allow_draft, expected_sha=expected_sha)
    return review

def apply(raw, root, path, approve_sha, *, create, allow_draft=False, expected_sha=None):
    if not valid_sha(approve_sha):
        raise ValueError("Independent guided-save approval required.")
    # Revalidate raw exact result and canonical candidate, then recheck the
    # file-bound approval again in project_patch.apply before any write.
    opened, file_approval, source = _prepare(raw, root, path, create=create, allow_draft=allow_draft, expected_sha=expected_sha)
    if not hmac.compare_digest(opened["approve_sha"], approve_sha):
        raise ValueError("Changed guided result/target; review a fresh preview.")
    evidence = opened["guided_result"]
    receipt = project_patch.apply(root, path, source, file_approval,
                                  create=create, expected_sha=expected_sha)
    return {"status": "verified_file_saved", "approval": approve_sha,
            "guided_result": evidence, "file_receipt": receipt,
            "qa_independently_verified_by_save": False}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preview", "apply"))
    parser.add_argument("--root", required=True)
    parser.add_argument("--file", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--create", action="store_true")
    mode.add_argument("--replace", action="store_true")
    parser.add_argument("--expect-sha")
    parser.add_argument("--allow-draft", action="store_true")
    parser.add_argument("--approve-sha")
    args = parser.parse_args(argv)
    try:
        if (args.action == "apply") != (args.approve_sha is not None):
            raise ValueError("Preview/apply approval mismatch.")
        raw = sys.stdin.buffer.read(MAX_RESULT+1)
        options = {"create": args.create, "allow_draft": args.allow_draft, "expected_sha": args.expect_sha}
        result = (preview(raw, args.root, args.file, **options) if args.action == "preview"
                  else apply(raw, args.root, args.file, args.approve_sha, **options))
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except (ValueError, RuntimeError, OSError, UnicodeError, OverflowError, TypeError, KeyError):
        print("Guided save refused or outcome not verified; inspect target before retrying.", file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())
