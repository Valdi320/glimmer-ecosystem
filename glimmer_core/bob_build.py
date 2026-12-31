"""Generate and inspect an explicit Bob-Pipe script in an isolated candidate lab."""
import argparse
import hashlib
import hmac
import json
import os
import pathlib
import re
import sys
import tempfile
from . import bob_asset,code_qa,secure_files,router,project_capabilities as caps,project_patch,session_transfer
from .cli import bounded_input

MAX_SCRIPT=32000

class EvaluationRejected(ValueError):
    def __init__(self,diagnostic):
        super().__init__("Incomplete Bob evaluation.")
        self.diagnostic=diagnostic

def diagnostic_of(phase):
    output=phase.get("output")
    if not isinstance(output,str) or router.contains_secret(output) or any(ord(c)<32 and c not in "\n\t\r" for c in output):
        return "Bob diagnostic withheld or unavailable."
    return output[:2000] or "Bob did not return a diagnostic."

def asset_path(value):
    if not isinstance(value,str) or not 1<=len(value)<=4096:raise ValueError("Explicit destination required.")
    p=pathlib.Path(value)
    if not p.is_absolute() or str(p)!=value or p.suffix.lower()!=".glb" or not caps.safe_name(p.name):
        raise ValueError("Explicit absolute safe GLB destination required.")
    return p

def save_at(parent,p,identity,raw):
    def verify():
        with secure_files.directory_fd(p.parent) as current:
            if session_transfer.destination_identity(current)!=identity:raise ValueError("Destination parent changed.")
    gid=os.fstat(parent).st_gid if os.fstat(parent).st_mode&0o2000 else os.getegid()
    secure_files.patch_create_at(parent,p.name,raw,gid,bob_asset.MAX_ASSET,verify)
    check,st=secure_files.read_at(parent,p.name,bob_asset.MAX_ASSET,private=True,with_stat=True)
    if st.st_nlink!=1 or check!=raw:raise ValueError("Candidate creation outcome not verified.")
    verify()

def validate_script(text):
    if not code_qa.safe_text(text,MAX_SCRIPT).strip() or router.contains_secret(text) or any(ord(c)<32 and c not in "\n\t" for c in text):
        raise ValueError("Invalid or potentially sensitive Bob script.")
    return text.encode("utf-8")

def build(script,*,bob,candidate,confirm_trusted_runtime=False,confirm_create_candidate=False,runner=code_qa.run_isolated):
    if confirm_trusted_runtime is not True or confirm_create_candidate is not True:
        raise ValueError("Explicit trusted runtime and candidate creation required.")
    source=validate_script(script);p=asset_path(candidate);binary=bob_asset.trusted_bob(bob)
    with secure_files.directory_fd(p.parent) as parent:
        identity=session_transfer.destination_identity(parent)
        secure_files.patch_require_absent(parent,p.name)
        with tempfile.TemporaryDirectory(prefix="glimmer-bob-build-") as directory:
            work=pathlib.Path(directory);f=work/"model.pipe";f.write_bytes(source);f.chmod(0o600)
            bob_asset.sandbox_ready(work,binary,runner)
            phase=runner(work,["/opt/bob","eval","--strict","--scene","--out","/work/candidate.glb","/work/model.pipe"],
                         timeout=20,writable=True,bob=binary,label="bob-eval")
            if phase["returncode"]!=0 or phase["timeout"] or phase["output_incomplete"]:
                raise EvaluationRejected(diagnostic_of(phase))
            if router.contains_secret(phase["output"]):raise ValueError("Potentially sensitive evaluation.")
            with secure_files.directory_fd(work) as fd:
                raw,st=secure_files.read_at(fd,"candidate.glb",bob_asset.MAX_ASSET,with_stat=True)
                if st.st_nlink!=1 or secure_files.read_at(fd,"model.pipe",MAX_SCRIPT)!=source:
                    raise ValueError("Unexpected change in temporary Bob input/output.")
            bob_asset.validate_glb(raw)
            inspection=bob_asset.inspect(str(work/"candidate.glb"),bob=bob,confirm_trusted_runtime=True,runner=runner)
            digest=hashlib.sha256(raw).hexdigest()
            if inspection["asset_sha256"]!=digest:raise ValueError("Inconsistent inspection.")
        # 0600 exact-byte creation, never a replacement of an existing asset.
        save_at(parent,p,identity,raw)
    return {"status":"verified_candidate_created","candidate":str(p),"candidate_sha256":digest,"script_sha256":hashlib.sha256(source).hexdigest(),
            "mesh_inspection":inspection,"untrusted_evaluation_log":phase["output"],"visual_quality_certified":False,"production_assets_replaced":False}

def prepared(candidate,output,expected_sha,parent):
    src=asset_path(candidate);dest=asset_path(output)
    if src==dest or not isinstance(expected_sha,str) or not re.fullmatch(r"[a-f0-9]{64}",expected_sha):
        raise ValueError("Distinct target and exact candidate digest required.")
    raw,digest=bob_asset.read_asset(str(src))
    if digest!=expected_sha:raise ValueError("Candidate changed; review again.")
    metadata=bob_asset.validate_glb(raw)
    identity=session_transfer.destination_identity(parent)
    secure_files.patch_require_absent(parent,dest.name)
    binding={"candidate":str(src),"destination":str(dest),"sha256":digest,"parent_identity":identity,"bytes":metadata["bytes"]}
    return raw,identity,dict(binding,approve_sha=hashlib.sha256(project_patch.canonical(binding)).hexdigest())

def preview_export(candidate,output,expected_sha):
    p=asset_path(output)
    with secure_files.directory_fd(p.parent) as parent:
        _,_,report=prepared(candidate,output,expected_sha,parent)
    return dict(report,status="preview")

def export(candidate,output,expected_sha,approve_sha,*,confirm_create=False):
    if confirm_create is not True or not isinstance(approve_sha,str) or not re.fullmatch(r"[a-f0-9]{64}",approve_sha):
        raise ValueError("Exact reviewed preview and creation approval required.")
    p=asset_path(output)
    with secure_files.directory_fd(p.parent) as parent:
        raw,identity,report=prepared(candidate,output,expected_sha,parent)
        if not hmac.compare_digest(approve_sha,report["approve_sha"]):raise ValueError("Export preview mismatch.")
        save_at(parent,p,identity,raw)
    return dict(report,status="verified_export_created",production_assets_replaced=False)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bob",required=True)
    parser.add_argument("--candidate",required=True)
    parser.add_argument("--confirm-trusted-runtime",action="store_true",required=True)
    parser.add_argument("--confirm-create-candidate",action="store_true",required=True)
    args=parser.parse_args()
    try:
        result=build(bounded_input(MAX_SCRIPT),bob=args.bob,candidate=args.candidate,
                     confirm_trusted_runtime=args.confirm_trusted_runtime,confirm_create_candidate=args.confirm_create_candidate)
        print(json.dumps(result,ensure_ascii=True));return 0
    except EvaluationRejected as exc:
        print(json.dumps({"status":"evaluation_refused","untrusted_diagnostic":exc.diagnostic,"candidate_written":False},ensure_ascii=True))
        return 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print("Bob build refused or incomplete; inspect destination before retry.",file=sys.stderr);return 2

def export_main():
    parser=argparse.ArgumentParser(description="Review and create a new GLB from an explicit candidate, without overwriting.")
    parser.add_argument("action",choices=("preview","apply"))
    parser.add_argument("--candidate",required=True)
    parser.add_argument("--output",required=True)
    parser.add_argument("--expect-sha",required=True)
    parser.add_argument("--approve-sha")
    parser.add_argument("--confirm-create",action="store_true")
    args=parser.parse_args()
    try:
        if args.action=="preview":
            if args.approve_sha is not None or args.confirm_create:raise ValueError("Preview cannot create.")
            result=preview_export(args.candidate,args.output,args.expect_sha)
        else:
            result=export(args.candidate,args.output,args.expect_sha,args.approve_sha,confirm_create=args.confirm_create)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print("GLB export refused or outcome not verified; inspect destination.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
