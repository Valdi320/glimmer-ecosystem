"""Review and extract a pinned local archive as inert files in a bounded offline sandbox."""
import argparse,copy,hashlib,hmac,json,os,pathlib,shutil,stat,sys,tempfile,uuid
from . import archive_extract_worker as worker,artifact_fetch as artifact,code_qa as q,proof_qa,runtime_bundle as bundle,secure_files,installer,project_capabilities as caps,model_profiles
from .cli import bounded_input

def source(data):
    caps.exact(data,"archive sha256 bytes format name")
    path=data["archive"]
    if not isinstance(path,str) or len(path)>500:raise ValueError("Explicit archive path required.")
    p=pathlib.Path(path)
    if not p.is_absolute() or p.as_posix()!=path or path.startswith("//") or ".." in p.parts:raise ValueError("Normalized archive path required.")
    caps.root_path(str(p.parent))
    if data["format"] not in ("zip","tar.gz") or not isinstance(data["sha256"],str) or not artifact.HASH.fullmatch(data["sha256"]):
        raise ValueError("Explicit supported format and archive digest required.")
    if type(data["bytes"]) is not int or not 1<=data["bytes"]<=artifact.MAX_BYTES:raise ValueError("Exact bounded archive size required.")
    name=data["name"]
    if not isinstance(name,str) or not artifact.NAME.fullmatch(name) or not caps.safe_name(name) or ".." in name:
        raise ValueError("Safe output directory name required.")
    raw=secure_files.read(p,data["bytes"])
    if len(raw)!=data["bytes"] or hashlib.sha256(raw).hexdigest()!=data["sha256"]:raise ValueError("Archive bytes changed.")
    return raw

def prepare(data,destination):
    raw=source(data);p=caps.root_path(destination)
    with secure_files.directory_fd(p) as parent:
        identity=artifact.parent_info(parent);artifact.absent(parent,data["name"])
    bound={"request":data,"destination":str(p),"destination_identity":identity}
    return {"status":"review_ready","archive_sha256":data["sha256"],"destination":str(p),"destination_identity":identity,
            "approval":hashlib.sha256(caps.canonical(bound)).hexdigest(),"extraction_performed":False,"executed":False},raw

def preview(data,destination):
    return prepare(data,destination)[0]

def observation(path):
    snap=bundle.snapshot(path)
    dirs=[rel for rel,_ in snap[1]]
    rows=[(rel,fp[2]) for rel,fp in snap[2]]
    if len(dirs)>worker.MAX_FILES*8 or not 1<=len(rows)<=worker.MAX_FILES or sum(size for _,size in rows)>worker.MAX_TOTAL or any(size>worker.MAX_FILE for _,size in rows):
        raise ValueError("Extracted result exceeds bounds.")
    if any(fp[-1]&0o111 for _,fp in snap[2]):raise ValueError("Executable output refused.")
    for rel in dirs:worker.parts(rel,True)
    for rel,_ in rows:worker.parts(rel)
    return {"directories":dirs,"rows":rows,"sha256":bundle.tree_digest(path,snap),"files":len(rows),"bytes":sum(size for _,size in rows)}

def publish(parent,destination,name,out,receipt):
    temp=".glimmer-archive-"+uuid.uuid4().hex;work=destination/temp;created=False
    try:
        os.mkdir(temp,0o700,dir_fd=parent);created=True
        for rel in receipt["directories"]:
            work.joinpath(*worker.parts(rel,True)).mkdir(mode=0o700,parents=True,exist_ok=True)
        for rel,size in receipt["rows"]:
            parts=worker.parts(rel)
            p=work.joinpath(*parts);p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            raw=secure_files.read(out.joinpath(*parts),size)
            if len(raw)!=size:raise ValueError("Extracted member changed.")
            secure_files.write_new(p,raw)
        if observation(out)!=receipt or observation(work)!=receipt:raise ValueError("Archive staging verification failed.")
        with secure_files.directory_fd(destination) as current:
            if artifact.parent_info(current)!=artifact.parent_info(parent):raise ValueError("Destination changed.")
        installer.rename_no_replace(parent,temp,name);created=False;os.fsync(parent)
        if observation(destination/name)!=receipt:raise ValueError("Published archive verification failed.")
        with secure_files.directory_fd(destination) as current:
            if artifact.parent_info(current)!=artifact.parent_info(parent):raise ValueError("Published destination changed.")
    finally:
        if created:
            try:shutil.rmtree(temp,dir_fd=parent)
            except FileNotFoundError:pass

def extract(data,destination,approval,*,confirm=False):
    if confirm is not True:raise ValueError("Explicit reviewed extraction required.")
    data=copy.deepcopy(data)
    plan,raw=prepare(data,destination)
    if not isinstance(approval,str) or not hmac.compare_digest(plan["approval"],approval):raise ValueError("Reviewed archive changed.")
    q.check_dependencies()
    p=pathlib.Path(plan["destination"])
    with secure_files.directory_fd(p) as parent,tempfile.TemporaryDirectory(prefix="glimmer-archive-stage-") as directory:
        if artifact.parent_info(parent)!=plan["destination_identity"]:raise ValueError("Destination changed.")
        w=pathlib.Path(directory);(w/"archive.bin").write_bytes(raw)
        script=pathlib.Path(worker.__file__).read_bytes();(w/"extract.py").write_bytes(script)
        pre=q.run_isolated(w,["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],label="sandbox_preflight")
        if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":raise ValueError("Offline sandbox unavailable.")
        result=q.run_isolated(w,["/usr/bin/python3","-I","-B","/work/extract.py","/work/archive.bin","/work/out",data["format"]],writable=True,timeout=20,label="archive_extract")
        if not proof_qa.clean(result):raise ValueError("Archive extraction failed or was refused.")
        counts=model_profiles.parse_arguments(result["output"])
        receipt=observation(w/"out")
        if counts!={"files":receipt["files"],"bytes":receipt["bytes"]}:raise ValueError("Archive receipt mismatch.")
        if secure_files.read(w/"archive.bin",data["bytes"])!=raw or secure_files.read(w/"extract.py",len(script))!=script or source(data)!=raw:raise ValueError("Archive or worker changed.")
        artifact.absent(parent,data["name"])
        publish(parent,p,data["name"],w/"out",receipt)
    return {"status":"extracted_inert","archive_sha256":data["sha256"],"tree_sha256":receipt["sha256"],
            "files":receipt["files"],"bytes":receipt["bytes"],"name":data["name"],"executed":False,"network_used":False,"publisher_trust_verified":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("preview","extract"))
    parser.add_argument("--destination",required=True);parser.add_argument("--approve")
    parser.add_argument("--confirm-extraction",action="store_true")
    a=parser.parse_args()
    try:
        data=model_profiles.parse_arguments(bounded_input(5000))
        if a.action=="preview":
            if a.approve or a.confirm_extraction:raise ValueError("Preview does not extract.")
            result=preview(data,a.destination)
        else:result=extract(data,a.destination,a.approve,confirm=a.confirm_extraction)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print("Archive refused or unconfirmed; no execution or overwrite.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
