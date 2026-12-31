"""Bounded independently approved batch of per-file patches; not an atomic transaction."""
import argparse
import hmac
import json
import sys
from . import project_patch as p, project_capabilities as caps, model_profiles

MAX_FILES=8
MAX_BYTES=4*p.MAX_FILE
MAX_PREVIEW=4*p.MAX_DIFF

def validate(root, spec):
    root=str(caps.root_path(root))
    if not isinstance(spec,dict) or set(spec)!={"changes"} or not isinstance(spec["changes"],list) or not 1<=len(spec["changes"])<=MAX_FILES:
        raise ValueError("Invalid bundle.")
    seen=set();rows=[];total=0
    for row in spec["changes"]:
        if not isinstance(row,dict) or not {"path","text","operation"}<=set(row)<={"path","text","operation","expected_sha"}:
            raise ValueError("Invalid change.")
        path=row["path"];parts=caps.rel(path)
        key=tuple(parts)
        if key in seen:raise ValueError("Duplicate path.")
        seen.add(key)
        op=row["operation"]
        if op not in ("replace","create") or not isinstance(row["text"],str):raise ValueError("Invalid operation.")
        after=row["text"].encode("utf-8");p.validate_text(after)
        total+=len(after)
        expected=row.get("expected_sha")
        if expected is not None and (not isinstance(expected,str) or not p.SHA.fullmatch(expected)):raise ValueError("Invalid expected hash.")
        if op=="create" and expected is not None:raise ValueError("Creation cannot have expected hash.")
        rows.append((path,after,{"create":op=="create","expected_sha":expected}))
    if total>MAX_BYTES:raise ValueError("Bundle size limit.")
    return root,rows

def _preview(root,rows):
    reports=[p.preview(root,path,after,**options) for path,after,options in rows]
    if len(p.canonical(reports))>MAX_PREVIEW:raise ValueError("Bundle preview exceeds limit.")
    binding={"version":1,"root":root,"ordered_file_approvals":[r["approve_sha"] for r in reports]}
    return {"status":"preview","root":root,"files":reports,"approve_sha":p.sha(p.canonical(binding)),"atomic":False,"automatic_rollback":False}

def preview(root,spec):
    return _preview(*validate(root,spec))

def apply(root,spec,approve_sha):
    if not isinstance(approve_sha,str) or not p.SHA.fullmatch(approve_sha):raise ValueError("Approval required.")
    root,rows=validate(root,spec)
    # Recompute every preview before making any change. Every file's actual apply
    # then repeats the guard. Do not infer completion from an observed file hash.
    proposal=_preview(root,rows)
    if not hmac.compare_digest(proposal["approve_sha"],approve_sha):raise ValueError("Bundle approval mismatch.")
    receipts=[]
    for i,((path,after,options),approved) in enumerate(zip(rows,proposal["files"])):
        try:
            item=p.apply(root,path,after,approved["approve_sha"],**options)
            if item.get("status") not in ("verified_replaced","verified_created"):raise ValueError("Unknown apply outcome.")
            receipts.append(item)
        except (ValueError,OSError,UnicodeError,OverflowError,TypeError):
            receipts.append({"path":path,"status":"unverified_or_refused","inspect_before_retry":True})
            receipts.extend({"path":remaining[0],"status":"not_attempted"} for remaining in rows[i+1:])
            return {"status":"partial_or_unverified","approve_sha":approve_sha,"files":receipts,
                    "atomic":False,"automatic_rollback":False,"fresh_preview_required":True}
    return {"status":"all_verified","approve_sha":approve_sha,"files":receipts,
            "atomic":False,"automatic_rollback":False,"fresh_preview_required":True}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("preview","apply"))
    parser.add_argument("--root",required=True)
    parser.add_argument("--approve-sha")
    args=parser.parse_args()
    try:
        if (args.action=="apply")!=(args.approve_sha is not None):raise ValueError("Approval mismatch.")
        raw=sys.stdin.buffer.read(1_500_001)
        if len(raw)>1_500_000:raise ValueError("Input too large.")
        spec=model_profiles.parse_arguments(raw.decode("utf-8"))
        result=preview(args.root,spec) if args.action=="preview" else apply(args.root,spec,args.approve_sha)
        print(json.dumps(result,ensure_ascii=True))
        return 0 if result["status"] in ("preview","all_verified") else 3
    except (ValueError,OSError,UnicodeError,OverflowError,TypeError):
        print("Bundle refused or not verified. Inspect files before retrying.",file=sys.stderr)
        return 2

if __name__=="__main__":sys.exit(main())
