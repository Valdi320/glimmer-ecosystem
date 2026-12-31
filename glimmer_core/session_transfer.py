"""Private explicit dialogue export and digest-checked import; no network."""
import argparse
import hashlib
import hmac
import json
import os
import pathlib
import re
import sys
from . import session_store, secure_files, model_profiles

FORMAT="glimmer-dialogue-transfer-v1"
LIMIT=session_store.LIMIT+4096

def canonical(obj):
    raw=json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
    if len(raw)>LIMIT:raise ValueError("Transfer too large.")
    return raw

def path_exact(value):
    if not isinstance(value,str) or not 1<=len(value)<=500:raise ValueError("Explicit file required.")
    p=pathlib.Path(value)
    if not p.is_absolute() or str(p)!=value or p.suffix.lower()!=".json" or p.name.startswith("."):raise ValueError("Explicit absolute JSON file required.")
    return p

def sha(raw):return hashlib.sha256(raw).hexdigest()

def destination_identity(fd):
    st=os.fstat(fd)
    if st.st_uid!=os.getuid() or st.st_mode&0o022:raise ValueError("Private user-owned export parent required.")
    return [st.st_dev,st.st_ino,st.st_uid,st.st_gid,st.st_mode]

def prepared(store,sid,output,parent):
    sid=session_store.session_id(sid);p=path_exact(output)
    if p==store.path or store.path in p.parents or store.path.resolve() in (p.parent.resolve(),*p.parent.resolve().parents):raise ValueError("Choose destination outside the session store.")
    secure_files.patch_require_absent(parent,p.name)
    identity=destination_identity(parent)
    record=store.get(sid)
    raw=canonical({"format":FORMAT,"source_session":sid,"messages":session_store.transcript(record["messages"])})
    report={"status":"preview","source_session":sid,"messages":len(record["messages"]),
            "sha256":sha(raw),"file":str(p),"network_used":False,"permissions_exported":False}
    binding={"version":1,"store":str(store.path),"destination":str(p),"parent_identity":identity,"report":report}
    return raw,dict(report,approve_sha=sha(canonical(binding))),identity

def preview_export(store,sid,output):
    p=path_exact(output)
    with secure_files.directory_fd(p.parent) as parent:
        _,report,_=prepared(store,sid,output,parent)
        return report

def export_dialogue(store,sid,output,approve_sha,*,confirm_private_export=False):
    if confirm_private_export is not True:raise ValueError("Explicit private export permission required.")
    if not isinstance(approve_sha,str) or not re.fullmatch(r"[a-f0-9]{64}",approve_sha):raise ValueError("Preview approval required.")
    p=path_exact(output)
    with secure_files.directory_fd(p.parent) as parent:
        raw,report,identity=prepared(store,sid,output,parent)
        if not hmac.compare_digest(report["approve_sha"],approve_sha):raise ValueError("Export preview changed.")
        def verify():
            with secure_files.directory_fd(p.parent) as current:
                if destination_identity(current)!=identity:raise ValueError("Export parent changed.")
        gid=os.fstat(parent).st_gid if os.fstat(parent).st_mode&0o2000 else os.getegid()
        secure_files.patch_create_at(parent,p.name,raw,gid,LIMIT,verify)
        check,st=secure_files.read_at(parent,p.name,LIMIT,private=True,with_stat=True)
        if st.st_nlink!=1 or sha(check)!=sha(raw):raise ValueError("Export outcome not verified.")
        verify()
    return dict(report,status="private_export_verified")

def read_bundle(value,expected):
    p=path_exact(value)
    if not isinstance(expected,str) or not re.fullmatch(r"[a-f0-9]{64}",expected):raise ValueError("Exact SHA256 required.")
    with secure_files.directory_fd(p.parent) as parent:
        raw,st=secure_files.read_at(parent,p.name,LIMIT,private=True,with_stat=True)
        if st.st_nlink!=1 or not hmac.compare_digest(sha(raw),expected):raise ValueError("Transfer identity mismatch.")
    obj=model_profiles.parse_arguments(raw.decode("utf-8"))
    if not isinstance(obj,dict) or set(obj)!={"format","source_session","messages"} or obj["format"]!=FORMAT:
        raise ValueError("Unsupported transfer format.")
    sid=session_store.session_id(obj["source_session"])
    messages=session_store.transcript(obj["messages"])
    if canonical({"format":FORMAT,"source_session":sid,"messages":messages})!=raw:raise ValueError("Noncanonical transfer refused.")
    return sid,messages

def import_dialogue(store,value,expected,*,confirm_private_import=False):
    if confirm_private_import is not True:raise ValueError("Explicit private import permission required.")
    original,messages=read_bundle(value,expected)
    target=hashlib.sha256(("glimmer-dialogue-import-v1:"+expected).encode("ascii")).hexdigest()[:32]
    if target==original:raise ValueError("Unexpected identity collision.")
    with store.lock() as parent:
        try:record,_=store.read_at(parent,target)
        except FileNotFoundError:
            record=store._create(messages,sid=target)
            status="private_import_verified"
        else:
            if record["messages"]!=messages:raise ValueError("Existing import target changed; no overwrite.")
            status="matching_session_exists"
        # Confirm actual stored text, not just the generated record.
        observed,_=store.read_at(parent,target)
        if observed["messages"]!=messages:raise ValueError("Imported text mismatch.")
    return {"status":status,"source_session":original,"new_session":target,"messages":len(messages),
            "sha256":expected,"network_used":False,"permissions_imported":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store",required=True)
    sub=parser.add_subparsers(dest="action",required=True)
    v=sub.add_parser("preview-export");v.add_argument("--session",required=True);v.add_argument("--output",required=True)
    e=sub.add_parser("export");e.add_argument("--session",required=True);e.add_argument("--output",required=True);e.add_argument("--approve-sha",required=True);e.add_argument("--confirm-private-export",action="store_true",required=True)
    i=sub.add_parser("import");i.add_argument("--input",required=True);i.add_argument("--sha256",required=True);i.add_argument("--confirm-private-import",action="store_true",required=True)
    args=parser.parse_args()
    try:
        store=session_store.Store(args.store)
        if args.action=="preview-export":r=preview_export(store,args.session,args.output)
        elif args.action=="export":r=export_dialogue(store,args.session,args.output,args.approve_sha,confirm_private_export=args.confirm_private_export)
        else:r=import_dialogue(store,args.input,args.sha256,confirm_private_import=args.confirm_private_import)
        print(json.dumps(r,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Private transfer refused or unverified; inspect destination before retry.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
