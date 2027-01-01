"""Reviewed offline execution or exact-output tests of selected Python project modules."""
import argparse,copy,hashlib,hmac,json,os,pathlib,sys,tempfile
from . import project_capabilities as caps,graphify_build,code_qa as q,proof_qa,model_profiles,secure_files
from .cli import bounded_input

MAX_FILES=16
MAX_TOTAL=graphify_build.MAX_BYTES
BOOTSTRAP="import sys,runpy,pathlib\nentry=sys.argv[1]\nsys.path.insert(0,'/work')\nif pathlib.Path(entry).parent!='.':sys.path.insert(0,'/work/'+str(pathlib.Path(entry).parent))\nsys.argv=['/work/'+entry]\nrunpy.run_path('/work/'+entry,run_name='__main__')\n"
COMPILE="import pathlib,sys\nfor path in sys.argv[1:]: compile(pathlib.Path('/work',path).read_bytes(),path,'exec')\nprint('GLIMMER_PYTHON_SOURCES_OK')\n"
PREFLIGHT=q.PREFLIGHT.replace("print('GLIMMER_SANDBOX_OK')","assert os.statvfs('/work').f_flag & os.ST_RDONLY\nprint('GLIMMER_SANDBOX_OK')")

def validate(data):
    caps.exact(data,"paths entry mode cases timeout")
    paths=data["paths"];mode=data["mode"];cases=data["cases"]
    if not isinstance(paths,list) or not 1<=len(paths)<=MAX_FILES or not isinstance(data["entry"],str) or mode not in ("observe","test"):
        raise ValueError("Explicit selected Python modules, entry and mode required.")
    seen=set()
    for path in paths:
        if not isinstance(path,str) or pathlib.PurePosixPath(path).suffix!=".py":raise ValueError("Only Python source paths supported.")
        caps.rel(path)
        if path in seen:raise ValueError("Duplicate selected path.")
        seen.add(path)
    if data["entry"] not in seen or type(data["timeout"]) is not int or not 1<=data["timeout"]<=q.MAX_TIMEOUT:
        raise ValueError("Entry must be selected and deadline bounded.")
    if not isinstance(cases,list) or not 1<=len(cases)<=q.MAX_CASES or (mode=="observe" and len(cases)!=1):
        raise ValueError("Observe requires one input; test requires one to eight independent cases.")
    for case in cases:
        caps.exact(case,"stdin expected_stdout" if mode=="test" else "stdin")
        q.safe_text(case["stdin"],q.MAX_INPUT)
        if mode=="test":q.safe_text(case["expected_stdout"],q.MAX_OUTPUT)
    return sorted(paths)

def prepare(registry,grant,data,*,expected_grant_sha=None):
    paths=validate(data)
    gsha,rows=graphify_build.read_batch(registry,grant,paths,max_bytes=MAX_TOTAL,expected_grant_sha=expected_grant_sha)
    refs=graphify_build.refs(rows)
    cases_sha=hashlib.sha256(caps.canonical(data["cases"])).hexdigest()
    bound={"grant":grant,"grant_sha256":gsha,"sources":refs,"entry":data["entry"],"mode":data["mode"],"cases_sha256":cases_sha,"timeout":data["timeout"]}
    return bound|{"approval":hashlib.sha256(caps.canonical(bound)).hexdigest()},rows

def preview(registry,grant,data):
    r,_=prepare(registry,grant,data);return r|{"status":"review_ready","execution_performed":False}

def run(registry,grant,data,approval,*,confirm=False,runner=q.run_isolated):
    if confirm is not True:raise ValueError("Explicit reviewed execution required.")
    data=copy.deepcopy(data)
    review,rows=prepare(registry,grant,data)
    if not isinstance(approval,str) or not hmac.compare_digest(review["approval"],approval):raise ValueError("Reviewed request changed.")
    q.check_dependencies();output=[];cases=[]
    with tempfile.TemporaryDirectory(prefix="glimmer-project-python-") as directory:
        w=pathlib.Path(directory)
        for row in rows:
            p=w/row["path"];p.parent.mkdir(parents=True,exist_ok=True);p.write_text(row["text"],encoding="utf-8")
        pre=runner(w,["/usr/bin/python3","-I","-B","-c",PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],label="sandbox_preflight")
        output.append(pre);status="sandbox_unavailable"
        if proof_qa.clean(pre) and pre["output"].strip()=="GLIMMER_SANDBOX_OK":
            c=runner(w,["/usr/bin/python3","-I","-B","-c",COMPILE,*[r["path"] for r in rows]],timeout=5,label="compile")
            output.append(c);status="compile_failed"
            if proof_qa.clean(c) and c["output"].strip()=="GLIMMER_PYTHON_SOURCES_OK":
                for i,case in enumerate(data["cases"],1):
                    r=runner(w,["/usr/bin/python3","-I","-B","-c",BOOTSTRAP,data["entry"]],stdin=case["stdin"],timeout=data["timeout"],label=f"case_{i}")
                    output.append(r)
                    ok=proof_qa.clean(r) and (data["mode"]=="observe" or r["output"]==case["expected_stdout"])
                    cases.append({"case":i,"passed":ok})
                status=(("observed" if data["mode"]=="observe" else "tests_pass") if all(x["passed"] for x in cases)
                        else ("run_failed" if data["mode"]=="observe" else "tests_failed"))
        for row in rows:
            if secure_files.read(w/row["path"],row["bytes"])!=row["text"].encode("utf-8"):raise ValueError("Isolated source changed.")
    again,_=prepare(registry,grant,data,expected_grant_sha=review["grant_sha256"])
    if again!=review:raise ValueError("Project source or grant changed during QA.")
    return {"status":status,"review":review,"steps":output,"cases":cases,"source_snapshot_rechecked":True,
            "production_actions_executed":False,"atomic_filesystem_snapshot":False,
            "universal_correctness_certified":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("preview","run"));parser.add_argument("--registry",required=True);parser.add_argument("--grant",required=True)
    parser.add_argument("--approve");parser.add_argument("--confirm-execution",action="store_true")
    a=parser.parse_args()
    try:
        data=model_profiles.parse_arguments(bounded_input(260000));registry=caps.Registry(a.registry)
        if a.action=="preview":
            if a.approve or a.confirm_execution:raise ValueError("Preview does not execute.")
            result=preview(registry,a.grant,data)
        else:result=run(registry,a.grant,data,a.approve,confirm=a.confirm_execution)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"] in ("review_ready","observed","tests_pass") else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print("Selected project Python QA refused or unconfirmed; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
