"""Optional Sculta CPU critique of explicit self-contained modeling scripts."""
import argparse
import hashlib
import json
import pathlib
import tempfile
import os
import re
import sys
from . import bob_build,bob_asset,code_qa,secure_files,router,model_profiles

MAX_CONTACTS=256
MAX_REQUIRED=16
PROFILES=("visual","general","mechanical","print")

def trusted_sculta(value):
    if not isinstance(value,str) or not 1<=len(value)<=4096:raise ValueError("Explicit Sculta binary required.")
    p=pathlib.Path(value)
    if not p.is_absolute() or ".." in p.parts or p.name!="sculta":raise ValueError("Select exact trusted Sculta binary.")
    with secure_files.directory_fd(p.parent):
        if p.is_symlink() or not p.is_file() or not os.access(p,os.X_OK):raise ValueError("Trusted real Sculta binary required.")
    return p

def name(value):
    if not isinstance(value,str) or not 1<=len(value)<=128 or not value.isprintable() or router.contains_secret(value):
        raise ValueError("Invalid part name.")
    return value

def kind(value):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,59}",value):raise ValueError("Invalid contact kind.")
    return value

def contact(row,*,oracle=False):
    keys={"a","b","kind"} if oracle else {"a","b","kind","min_distance"}
    if not isinstance(row,dict) or set(row)!=keys:raise ValueError("Invalid contact record.")
    a,b=name(row["a"]),name(row["b"])
    if a==b:raise ValueError("Self contact.")
    r={"a":a,"b":b,"kind":kind(row["kind"])}
    if not oracle:
        if not bob_asset.finite(row["min_distance"]) or row["min_distance"]<0:raise ValueError("Invalid contact distance.")
        r["min_distance"]=row["min_distance"]
    return r

def normalized(raw):
    data=model_profiles.parse_arguments(raw)
    if not isinstance(data,dict) or set(data)!={"boolean_approximate","clean","contacts","findings","warnings"} or type(data["boolean_approximate"]) is not bool or type(data["clean"]) is not bool:
        raise ValueError("Invalid Sculta critique.")
    contacts=data["contacts"];findings=data["findings"];warnings=data["warnings"]
    if not isinstance(contacts,list) or len(contacts)>MAX_CONTACTS or not isinstance(findings,list) or len(findings)>128 or not isinstance(warnings,list) or len(warnings)>128:
        raise ValueError("Oversized or invalid critique.")
    rows=[];seen=set()
    for c in contacts:
        row=contact(c);pair=frozenset((row["a"],row["b"]))
        if pair in seen:raise ValueError("Duplicate contact pair.")
        seen.add(pair);rows.append(row)
    if router.contains_secret(raw):raise ValueError("Potentially sensitive critique.")
    return {"boolean_approximate":data["boolean_approximate"],"clean":data["clean"],"contacts":rows,"untrusted_findings":findings,"untrusted_warnings":warnings}

def oracle_of(value):
    if not isinstance(value,dict) or not set(value)<={"required_contacts","forbid_intersections"}:
        raise ValueError("Invalid independent contact criteria.")
    required=value.get("required_contacts",[])
    if not isinstance(required,list) or len(required)>MAX_REQUIRED or type(value.get("forbid_intersections",False)) is not bool:
        raise ValueError("Invalid contact criteria.")
    rows=[];seen=set()
    for item in required:
        r=contact(item,oracle=True);pair=frozenset((r["a"],r["b"]))
        if pair in seen:raise ValueError("Duplicate required pair.")
        seen.add(pair);rows.append(r)
    return {"required_contacts":rows,"forbid_intersections":value.get("forbid_intersections",False)}

def judge(report,oracle):
    actual={frozenset((r["a"],r["b"])):r["kind"] for r in report["contacts"]}
    required=oracle["required_contacts"]
    checked=bool(required or oracle["forbid_intersections"])
    failures=[]
    if checked and report["boolean_approximate"]:failures.append("boolean_approximate")
    for row in required:
        if actual.get(frozenset((row["a"],row["b"])))!=row["kind"]:failures.append({"required_contact":row})
    if oracle["forbid_intersections"] and any(r["kind"]=="Intersecting" for r in report["contacts"]):
        failures.append("intersecting_parts")
    return checked,failures

def critique(script,*,sculta,confirm_trusted_runtime=False,profile="visual",oracle=None,runner=code_qa.run_isolated):
    if confirm_trusted_runtime is not True:raise ValueError("Explicit trusted Sculta runtime approval required.")
    if profile not in PROFILES:raise ValueError("Invalid profile.")
    spec=oracle_of({} if oracle is None else oracle)
    raw=bob_build.validate_script(script);binary=trusted_sculta(sculta)
    code_qa.check_dependencies()
    with tempfile.TemporaryDirectory(prefix="glimmer-sculta-") as directory:
        work=pathlib.Path(directory);f=work/"model.pipe";f.write_bytes(raw);f.chmod(0o600)
        pre=runner(work,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,
                         os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],
                   timeout=5,sculta=binary,label="sculta-preflight")
        if pre["returncode"]!=0 or pre["timeout"] or pre["output_incomplete"] or pre["output"].strip()!="GLIMMER_SANDBOX_OK":
            raise ValueError("Sculta sandbox unavailable.")
        version=runner(work,["/opt/sculta","--version"],timeout=5,sculta=binary,label="sculta-version")
        if version["returncode"]!=0 or version["timeout"] or version["output_incomplete"] or version["output"].splitlines()[:1]!=["sculta 0.6.0"]:
            raise ValueError("Unsupported Sculta version.")
        phase=runner(work,["/opt/sculta","lint","--dialect","pipe","--strict","--no-fs","--json","--critique","--profile",profile,
                           "--report-disjoint","/work/model.pipe"],timeout=10,sculta=binary,label="sculta-critique")
        if phase["returncode"]!=0 or phase["timeout"] or phase["output_incomplete"]:raise ValueError("Incomplete Sculta critique.")
        report=normalized(phase["output"])
        with secure_files.directory_fd(work) as fd:
            if secure_files.read_at(fd,"model.pipe",bob_build.MAX_SCRIPT)!=raw:raise ValueError("Input changed.")
    checked,failures=judge(report,spec)
    return {"status":"observed_critique" if not failures else "contact_criteria_failed","source_sha256":hashlib.sha256(raw).hexdigest(),
            "sculta_version":"0.6.0","profile":profile,"observations":report,"oracle":spec,"independent_criteria_passed":checked and not failures,
            "failed_criteria":failures,"visual_quality_certified":False,"physical_simulation_verified":False,"production_actions_executed":False},3 if failures else 0

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sculta",required=True)
    parser.add_argument("--profile",choices=PROFILES,default="visual")
    parser.add_argument("--confirm-trusted-runtime",action="store_true",required=True)
    args=parser.parse_args()
    try:
        req=model_profiles.parse_arguments(sys.stdin.buffer.read(200001).decode("utf-8"))
        caps={"script","oracle"}
        if not isinstance(req,dict) or not {"script"}<=set(req)<=caps:raise ValueError("Invalid request.")
        result,rc=critique(req["script"],sculta=args.sculta,profile=args.profile,oracle=req.get("oracle"),confirm_trusted_runtime=args.confirm_trusted_runtime)
        print(json.dumps(result,ensure_ascii=True));return rc
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print("Sculta critique refused or incomplete; no asset modified.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
