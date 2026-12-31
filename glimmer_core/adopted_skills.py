"""Owner-reviewed declarative guide or fixed offline executable skill."""
import argparse,hashlib,hmac,json,os,pathlib,re,sys,tempfile,urllib.parse
from . import secure_files,session_transfer,code_qa,proof_qa,router,model_profiles

ID=re.compile(r"[a-z][a-z0-9-]{1,39}\Z")
HASH=re.compile(r"[0-9a-f]{64}\Z")
MAX_RECEIPT=128*1024
DENIED={"bash","sh","zsh","fish","sudo","su","pkexec","curl","wget","ssh","scp","python","python3","perl","ruby","env","systemctl","flatpak-spawn","rm","dd","node","bun","deno"}
def canonical(x):return json.dumps(x,ensure_ascii=True,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()
def text(x,n,empty=False):
    if not isinstance(x,str) or len(x.encode())>n or (not x.strip() and not empty) or any(ord(c)<32 and c not in "\n\r\t" for c in x) or router.contains_secret(x):raise ValueError("Invalid or potentially sensitive manifest text.")
    return x
def sid_of(value):
    if not isinstance(value,str) or not ID.fullmatch(value):raise ValueError("Invalid skill ID.")
    return value
def trusted_binary(value):
    p=pathlib.Path(text(value,4096))
    if not p.is_absolute() or ".." in p.parts or p.name.lower() in DENIED or re.fullmatch(r"python\d+(?:\.\d+)?",p.name.lower()):raise ValueError("Explicit non-interpreter executable required.")
    with secure_files.directory_fd(p.parent):
        if p.is_symlink() or not p.is_file() or not os.access(p,os.X_OK):raise ValueError("Trusted real executable required.")
    return p
def work_path(value):
    v=text(value,200)
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*(?:/[a-zA-Z0-9][a-zA-Z0-9._-]*){0,7}",v):
        raise ValueError("Bounded relative project path required.")
    p=pathlib.PurePosixPath(v)
    if p.is_absolute() or any(x in (".","..") or x.startswith(".") for x in p.parts):
        raise ValueError("Invalid project path.")
    return p

def project_of(project,extension):
    if not isinstance(project,dict) or set(project)!={"input_path","files"} or not isinstance(project["files"],dict) or len(project["files"])>16:
        raise ValueError("Invalid project template.")
    source=work_path(project["input_path"])
    if source.suffix!=extension:raise ValueError("Input extension differs from template.")
    all_paths=[source];total=0
    for name,value in project["files"].items():
        p=work_path(name);text(value,16000,empty=True);total+=len(value.encode())
        all_paths.append(p)
    if total>64000 or len(set(all_paths))!=len(all_paths):
        raise ValueError("Duplicate or oversized project template.")
    for p in all_paths:
        if any(other!=p and p in other.parents for other in all_paths):raise ValueError("Project file/directory collision.")
    return source

def bundle_spec(r):
    if "bundle" not in r:return None
    b=r["bundle"]
    if not isinstance(b,dict) or set(b)!={"root","entry","tree_sha256"} or not isinstance(b["tree_sha256"],str) or not HASH.fullmatch(b["tree_sha256"]):
        raise ValueError("Explicit pinned runtime bundle required.")
    root=pathlib.Path(text(b["root"],4096));entry=work_path(b["entry"])
    if not root.is_absolute() or ".." in root.parts or root==pathlib.Path(root.anchor) or root==pathlib.Path.home() or len(root.parts)<3:
        raise ValueError("Select dedicated runtime directory.")
    if root/entry!=pathlib.Path(r["executable"]):raise ValueError("Executable is not the selected bundle entry.")
    with secure_files.directory_fd(root):pass
    return root,entry

def observed_bundle(r):
    info=bundle_spec(r)
    if info is None:return None
    from . import runtime_bundle
    root,entry=info
    snapshot=runtime_bundle.verified(root,r["bundle"]["tree_sha256"])
    return root,entry,snapshot

def artifact_path(operation,project):
    artifact=operation.get("artifact")
    if artifact is None:return None
    if project is None or not isinstance(artifact,dict) or not {"kind","path"}<=set(artifact)<={"kind","path","run_script"} or artifact["kind"]!="elf":
        raise ValueError("Only a declared ELF artifact in a project is supported.")
    p=work_path(artifact["path"])
    all_paths=[project,*[work_path(k) for k in operation["project"]["files"]]]
    if any(p==q or p in q.parents or q in p.parents for q in all_paths):
        raise ValueError("Artifact and source collide.")
    if "run_script" in artifact:
        run=work_path(artifact["run_script"])
        if run.suffix!=".txt" or run.as_posix() not in operation["project"]["files"]:
            raise ValueError("Fixed run script must be an explicit text template, not source.")
    return p

def structured_arg(arg,filename,artifact,bundle):
    if not isinstance(arg,dict) or set(arg)!={"kind","path","prefix","suffix"}:
        raise ValueError("Invalid reviewed path argument.")
    k=arg["kind"]
    for field in ("prefix","suffix"):
        if not isinstance(arg[field],str) or not re.fullmatch(r"[A-Za-z0-9._+=,-]{0,80}",arg[field]):
            raise ValueError("Invalid fixed prefix/suffix.")
    if k=="bundle":
        if bundle is None:raise ValueError("Bundle path without pinned bundle.")
        path=work_path(arg["path"])
        if not (bundle[0]/path).is_file() or (bundle[0]/path).is_symlink():raise ValueError("Bundle file not available.")
        target="/opt/adopted-bundle/"+path.as_posix()
    elif k=="input" and arg["path"] is None:target="/work/"+filename.as_posix()
    elif k=="artifact" and arg["path"] is None and artifact is not None:target="/work/"+artifact.as_posix()
    else:raise ValueError("Unsupported reviewed path argument.")
    return arg["prefix"]+target+arg["suffix"]

def read_artifact(work,path):
    dest=work/path
    with secure_files.directory_fd(dest.parent) as fd:
        raw,st=secure_files.read_at(fd,dest.name,code_qa.ARTIFACT_LIMIT,with_stat=True)
    if st.st_nlink!=1 or not st.st_mode&0o111 or not raw.startswith(b"\x7fELF"):
        raise ValueError("Verified regular executable ELF artifact required.")
    return dest,hashlib.sha256(raw).hexdigest()


def validate(m):
    if not isinstance(m,dict) or set(m)!={"id","name","version","aliases","purpose","guide","sources","runtime"}:raise ValueError("Invalid skill manifest.")
    sid_of(m["id"])
    for k,n in (("name",100),("version",80),("purpose",600),("guide",6000)):text(m[k],n)
    aliases=m["aliases"];sources=m["sources"]
    if not isinstance(aliases,list) or not 1<=len(aliases)<=12 or len(set(aliases))!=len(aliases):raise ValueError("Invalid aliases.")
    for alias in aliases:
        if not re.fullmatch(r"[\w .+#-]{2,80}",text(alias,80)):raise ValueError("Invalid alias.")
    if not isinstance(sources,list) or not 1<=len(sources)<=8:raise ValueError("Document source URLs required.")
    for url in sources:
        p=urllib.parse.urlsplit(text(url,500))
        if p.scheme!="https" or not p.hostname or p.username or p.password or p.fragment:raise ValueError("HTTPS source link without credentials required.")
    r=m["runtime"]
    if r is None:return m
    if not isinstance(r,dict) or not {"executable","sha256","operations"}<=set(r)<={"executable","sha256","operations","bundle"} or not isinstance(r["sha256"],str) or not HASH.fullmatch(r["sha256"]):raise ValueError("Invalid executable manifest.")
    trusted_binary(r["executable"]);bundle_spec(r);ops=r["operations"]
    if not isinstance(ops,dict) or not 1<=len(ops)<=12:raise ValueError("Explicit fixed operations required.")
    for op,o in ops.items():
        sid_of(op)
        if not isinstance(o,dict) or not {"argv","extension","description","smoke_input","smoke_output"}<=set(o)<={"argv","extension","description","smoke_input","smoke_output","project","artifact"}:raise ValueError("Invalid operation.")
        text(o["description"],500);text(o["smoke_input"],8000);text(o["smoke_output"],4000)
        if not isinstance(o["extension"],str) or not re.fullmatch(r"\.[a-z0-9]{1,12}",o["extension"]):raise ValueError("Invalid extension.")
        project=project_of(o["project"],o["extension"]) if "project" in o else None
        artifact=artifact_path(o,project)
        args=o["argv"]
        if not isinstance(args,list) or not 1<=len(args)<=25 or args.count("{input}") not in ((0,1) if project is not None else (1,)):
            raise ValueError("Exact input placeholder or explicit project template required.")
        for arg in args:
            if isinstance(arg,dict):
                if project is None:raise ValueError("Structured argument requires explicit project.")
                info=bundle_spec(r)
                structured_arg(arg,project,artifact,info)
                continue
            if arg=="{input}" or (project is not None and arg=="/work"):continue
            if not re.fullmatch(r"[A-Za-z0-9._+=,-]{1,150}",text(arg,150)):raise ValueError("Only fixed path-free argument tokens allowed.")
    return m

def observed_binary(m):
    if m["runtime"] is None:return None
    r=m["runtime"];p=trusted_binary(r["executable"])
    if proof_qa.file_hash(p)!=r["sha256"]:raise ValueError("Executable fingerprint mismatch.")
    observed_bundle(r)
    return p

def invoke(m,op,source,runner=code_qa.run_isolated):
    validate(m);binary=observed_binary(m)
    if binary is None or op not in m["runtime"]["operations"]:raise ValueError("Unregistered operation.")
    source=text(source,32000,empty=True);o=m["runtime"]["operations"][op]
    code_qa.check_dependencies()
    with tempfile.TemporaryDirectory(prefix="glimmer-adopted-skill-") as directory:
        w=pathlib.Path(directory);project=o.get("project")
        filename=project_of(project,o["extension"]) if project is not None else pathlib.PurePosixPath("input"+o["extension"])
        contents={pathlib.PurePosixPath(k):v.encode() for k,v in (project["files"].items() if project else [])}
        contents[filename]=source.encode()
        for rel,raw in contents.items():
            dest=w/rel;dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            dest.write_bytes(raw);dest.chmod(0o600)
        artifact=artifact_path(o,filename if project is not None else None)
        if artifact is not None:
            (w/artifact).parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        bundle=observed_bundle(m["runtime"])
        mounts={"adopted":binary} if bundle is None else {"adopted_bundle":bundle[0]}
        exe="/opt/adopted-binary" if bundle is None else "/opt/adopted-bundle/"+bundle[1].as_posix()
        pre=runner(w,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],timeout=5,label="skill-preflight",**mounts)
        if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":raise ValueError("Skill sandbox unavailable.")
        args=[exe,*[structured_arg(x,filename,artifact,bundle) if isinstance(x,dict)
                    else ("/work/"+filename.as_posix()) if x=="{input}" else x for x in o["argv"]]]
        r=runner(w,args,timeout=15 if artifact is not None else 10,writable=True,label="skill-compile",**mounts) if artifact is not None else runner(w,args,timeout=10,label="skill-operation",**mounts)
        compiled=None
        for rel,raw in contents.items():
            dest=w/rel
            with secure_files.directory_fd(dest.parent) as fd:
                if secure_files.read_at(fd,dest.name,32000)!=raw:raise ValueError("Input or template changed.")
        if artifact is not None and proof_qa.clean(r):
            compiled=r
            program,artifact_sha=read_artifact(w,artifact)
            with tempfile.TemporaryDirectory(prefix="glimmer-skill-elf-") as execution:
                isolated=pathlib.Path(execution)
                run_args=["/opt/benchmark-program"]
                if "run_script" in o["artifact"]:
                    rel=work_path(o["artifact"]["run_script"])
                    script=isolated/rel
                    script.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                    script.write_bytes(contents[rel]);script.chmod(0o600)
                    run_args+=["--run","/work/"+rel.as_posix()]
                pre=runner(isolated,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],timeout=5,benchmark_program=program,label="skill-elf-preflight")
                if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":raise ValueError("ELF sandbox unavailable.")
                r=runner(isolated,run_args,timeout=5,benchmark_program=program,label="skill-elf-run")
                if "run_script" in o["artifact"]:
                    with secure_files.directory_fd(script.parent) as fd:
                        if secure_files.read_at(fd,script.name,16000)!=contents[rel]:
                            raise ValueError("Run script changed.")
            if read_artifact(w,artifact)[1]!=artifact_sha:raise ValueError("Compiled artifact changed.")
            for rel,raw in contents.items():
                dest=w/rel
                with secure_files.directory_fd(dest.parent) as fd:
                    if secure_files.read_at(fd,dest.name,32000)!=raw:raise ValueError("Input or template changed.")
    if observed_binary(m)!=binary:raise ValueError("Executable changed.")
    result={"ok":proof_qa.clean(r),"returncode":r["returncode"],"timeout":r["timeout"],"output_incomplete":r["output_incomplete"],"untrusted_output":r["output"]}
    if compiled is not None:result|={"artifact_sha256":artifact_sha,"compile_diagnostic":compiled["output"],"formal_correctness_certified":False}
    return result

class Registry:
    def __init__(self,path):
        self.path=pathlib.Path(path).absolute()
    def initialize(self):secure_files.mkdir(self.path)
    def private(self,fd):
        st=os.fstat(fd)
        if st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError("Private user-owned registry required.")
    def preview(self,m):
        validate(m);observed_binary(m)
        with secure_files.directory_fd(self.path) as fd:
            self.private(fd);identity=session_transfer.destination_identity(fd);secure_files.patch_require_absent(fd,m["id"]+".json")
        binding={"identity":identity,"manifest":m}
        return {"approval":digest(binding),"manifest":m,"registry_identity":identity,"execution_performed":False}
    def adopt(self,m,approval,*,confirm=False,executor=invoke):
        if confirm is not True or not isinstance(approval,str) or not HASH.fullmatch(approval):raise ValueError("Exact reviewed approval required.")
        p=self.preview(m)
        if not hmac.compare_digest(approval,p["approval"]):raise ValueError("Manifest or registry changed.")
        smoke={}
        if m["runtime"] is not None:
            for op,o in m["runtime"]["operations"].items():
                r=executor(m,op,o["smoke_input"])
                if r.get("ok") is not True or r.get("untrusted_output")!=o["smoke_output"]:raise ValueError("Exact smoke test failed.")
                smoke[op]=True
        data={"manifest":m,"manifest_sha256":digest(m),"exact_smoke":smoke,"guide_only":m["runtime"] is None};raw=canonical(data)
        if len(raw)>MAX_RECEIPT:raise ValueError("Receipt exceeds limit.")
        with secure_files.directory_fd(self.path) as fd:
            self.private(fd)
            if session_transfer.destination_identity(fd)!=p["registry_identity"]:raise ValueError("Registry changed.")
            def check():
                with secure_files.directory_fd(self.path) as current:
                    self.private(current)
                    if session_transfer.destination_identity(current)!=p["registry_identity"]:raise ValueError("Registry changed.")
                observed_binary(m)
            gid=os.fstat(fd).st_gid if os.fstat(fd).st_mode&0o2000 else os.getegid()
            secure_files.patch_create_at(fd,m["id"]+".json",raw,gid,MAX_RECEIPT,check)
            r,st=secure_files.read_at(fd,m["id"]+".json",MAX_RECEIPT,private=True,with_stat=True)
            if r!=raw or st.st_nlink!=1:raise ValueError("Receipt creation not verified.")
            check()
        return {"status":"skill_adopted","id":m["id"],"manifest_sha256":data["manifest_sha256"],"exact_smoke":smoke,"guide_only":data["guide_only"],"automatic_download":False}
    def read(self,sid):
        with secure_files.directory_fd(self.path) as fd:
            self.private(fd);raw,st=secure_files.read_at(fd,sid_of(sid)+".json",MAX_RECEIPT,private=True,with_stat=True)
            if st.st_nlink!=1:raise ValueError("Hardlinked receipt refused.")
        d=model_profiles.parse_arguments(raw.decode("utf-8"))
        if set(d)!={"manifest","manifest_sha256","exact_smoke","guide_only"} or digest(d["manifest"])!=d["manifest_sha256"]:raise ValueError("Receipt integrity failed.")
        m=validate(d["manifest"])
        if m["id"]!=sid or d["guide_only"] is not (m["runtime"] is None) or d["exact_smoke"]!=({k:True for k in m["runtime"]["operations"]} if m["runtime"] else {}):raise ValueError("Unverified skill.")
        return d
    def list(self):
        names=[]
        with secure_files.directory_fd(self.path) as fd:
            self.private(fd)
            with os.scandir(fd) as entries:
                for i,entry in enumerate(entries):
                    if i>=1024:raise ValueError("Registry exceeds entry bound.")
                    name=entry.name
                    if name.endswith(".json") and ID.fullmatch(name[:-5]):names.append(name[:-5])
        rows=[];invalid=[]
        for sid in sorted(names):
            try:
                d=self.read(sid);m=d["manifest"];rows.append({"id":sid,"name":m["name"],"version":m["version"],"guide_only":d["guide_only"],"manifest_sha256":d["manifest_sha256"]})
            except (ValueError,OSError,TypeError,KeyError):invalid.append(sid)
        return {"skills":rows,"invalid":invalid}
    def run(self,sid,op,source,*,expected_manifest_sha,confirm=False):
        if confirm is not True:raise ValueError("Explicit skill execution required.")
        d=self.read(sid)
        if expected_manifest_sha!=d["manifest_sha256"]:raise ValueError("Skill version changed.")
        r=invoke(d["manifest"],op,source)
        if self.read(sid)!=d:raise ValueError("Receipt changed during execution.")
        return {"id":sid,"operation":op,"manifest_sha256":expected_manifest_sha,"result":r,"production_actions_executed":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("init","preview","adopt","show","list","run"));parser.add_argument("--registry",required=True)
    parser.add_argument("--id");parser.add_argument("--operation");parser.add_argument("--approve");parser.add_argument("--expected-manifest-sha");parser.add_argument("--confirm",action="store_true")
    a=parser.parse_args();r=Registry(a.registry)
    try:
        if a.action=="init":r.initialize();result={"status":"private_registry_created"}
        elif a.action in ("preview","adopt"):
            raw=sys.stdin.buffer.read(MAX_RECEIPT+1)
            if len(raw)>MAX_RECEIPT:raise ValueError("Manifest too large.")
            m=model_profiles.parse_arguments(raw.decode("utf-8"))
            result=r.preview(m) if a.action=="preview" else r.adopt(m,a.approve,confirm=a.confirm)
        elif a.action=="show":result=r.read(a.id)
        elif a.action=="list":result=r.list()
        else:
            result=r.run(a.id,a.operation,sys.stdin.buffer.read(32001).decode("utf-8"),expected_manifest_sha=a.expected_manifest_sha,confirm=a.confirm)
        print(json.dumps(result,ensure_ascii=True));return 0 if a.action!="run" or result["result"]["ok"] else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print("Skill refused or incomplete; no automatic installation or existing receipt replacement.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
