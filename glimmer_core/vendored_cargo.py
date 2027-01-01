"""Reviewed single-package vendored Cargo QA using a pinned local rootless container."""
import argparse,hashlib,hmac,json,os,pathlib,re,subprocess,sys,tempfile,tomllib,uuid,selectors,time
from . import project_capabilities as caps,secure_files,runtime_bundle as bundle,model_profiles,router
from .cli import bounded_input

PODMAN="/usr/bin/podman"
HASH=re.compile(r"[0-9a-f]{64}")
PART=re.compile(r"[A-Za-z0-9_.+-]{1,160}")
VENDOR_CONFIG={"source":{"crates-io":{"replace-with":"vendored-sources"},"vendored-sources":{"directory":"vendor"}}}
REGISTRY="registry+https://github.com/rust-lang/crates.io-index"
MAX_TOTAL=128*1024*1024
MAX_FILE=8*1024*1024
MAX_OUTPUT=128*1024
SUMMARY=re.compile(r"^test result: (ok|FAILED)\. ([0-9]+) passed; ([0-9]+) failed; ([0-9]+) ignored; ([0-9]+) measured; ([0-9]+) filtered out; finished in [0-9.]+s$",re.M)

def safe_rel(rel):
    if not isinstance(rel,str) or not 1<=len(rel)<=600:raise ValueError("Invalid snapshot path.")
    parts=rel.split("/")
    if len(parts)>12 or any(not PART.fullmatch(x) or x in (".","..",".git",".ssh",".env","target") or caps.SENSITIVE.search(x) for x in parts):
        raise ValueError("Unsafe snapshot path.")
    return parts

def valid_file(rel):
    parts=safe_rel(rel)
    if rel in ("Cargo.toml","Cargo.lock",".cargo/config.toml"):return
    if parts[0] in ("src","tests") and len(parts)>=2 and pathlib.PurePosixPath(rel).suffix==".rs":return
    if parts[0]=="vendor" and len(parts)>=3:return
    raise ValueError("Only explicit single-package Rust sources, lock and vendor accepted.")

def read_tree(root):
    snap=bundle.snapshot(root);files={};total=0
    for rel,fp in snap[2]:
        valid_file(rel);total+=fp[2]
        if total>MAX_TOTAL or fp[2]>MAX_FILE:raise ValueError("Snapshot exceeds size limits.")
        p=root/rel
        with secure_files.directory_fd(p.parent) as fd:
            raw,st=secure_files.read_at(fd,p.name,MAX_FILE,with_stat=True)
        if st.st_nlink!=1 or bundle.identity(st)!=fp:raise ValueError("Source file changed or is hardlinked.")
        if not rel.startswith("vendor/") and router.contains_secret(raw.decode("utf-8","strict")):
            raise ValueError("Potentially sensitive local source refused.")
        files[rel]=raw
    for rel,_ in snap[1]:safe_rel(rel)
    if bundle.snapshot(root)!=snap:raise ValueError("Snapshot changed.")
    h=hashlib.sha256()
    for rel,raw in sorted(files.items()):h.update(rel.encode()+b"\0"+hashlib.sha256(raw).digest())
    return files,h.hexdigest(),total,snap[0][:2]

def toml(raw):
    return tomllib.loads(raw.decode("utf-8"))

def package_key(p):
    if not isinstance(p,dict) or not all(isinstance(p.get(k),str) and PART.fullmatch(p[k]) for k in ("name","version")):
        raise ValueError("Invalid package identity.")
    return p["name"],p["version"]

def validate_manifest(raw):
    d=toml(raw)
    if not isinstance(d,dict) or not {"package"}<=set(d)<={"package","dependencies","dev-dependencies","features","lib"}:
        raise ValueError("Single package only; no custom workspace, target, build or profile configuration.")
    pkg=d["package"]
    package_identity=package_key(pkg)
    if pkg.get("edition","2015") not in ("2018","2021","2024") or pkg.get("build",False) is not False or "links" in pkg:
        raise ValueError("Supported edition and no root build script required.")
    lib=d.get("lib",{})
    if not isinstance(lib,dict) or not set(lib)<={"path","name","doctest"} or lib.get("path","src/lib.rs")!="src/lib.rs":
        raise ValueError("Fixed library root required.")
    for key in ("dependencies","dev-dependencies"):
        deps=d.get(key,{})
        if not isinstance(deps,dict):raise ValueError("Invalid dependency table.")
        for spec in deps.values():
            if isinstance(spec,str):continue
            if not isinstance(spec,dict) or not set(spec)<={"version","features","default-features","optional","package"} or not isinstance(spec.get("version"),str):
                raise ValueError("Registry dependency with explicit version only.")
    return package_identity

def validate_vendor(files):
    for n in ("Cargo.toml","Cargo.lock","src/lib.rs",".cargo/config.toml"):
        if n not in files:raise ValueError("Missing complete snapshot file.")
    root_pkg=validate_manifest(files["Cargo.toml"])
    if toml(files[".cargo/config.toml"])!=VENDOR_CONFIG:raise ValueError("Only fixed vendor source configuration required.")
    lock=toml(files["Cargo.lock"]);pkgs=lock.get("package")
    if lock.get("version") not in (3,4) or set(lock)!={"version","package"}:raise ValueError("Expected fixed Cargo.lock format.")
    if not isinstance(pkgs,list) or not pkgs:raise ValueError("Cargo.lock packages required.")
    registry={};roots=[]
    for p in pkgs:
        key=package_key(p)
        if "source" not in p:roots.append(key);continue
        if p["source"]!=REGISTRY or not isinstance(p.get("checksum"),str) or not HASH.fullmatch(p["checksum"]) or key in registry:
            raise ValueError("Only exact crates.io checksums accepted.")
        registry[key]=p["checksum"]
    if roots!=[root_pkg] or not registry:raise ValueError("One root package and vendored dependencies required.")
    crates={}
    for rel,raw in files.items():
        parts=rel.split("/")
        if parts[0]=="vendor":crates.setdefault(parts[1],{})["/".join(parts[2:])]=raw
    seen=set()
    for body in crates.values():
        if not {"Cargo.toml",".cargo-checksum.json"}<=set(body):raise ValueError("Incomplete vendored crate.")
        p=toml(body["Cargo.toml"])["package"];key=package_key(p)
        m=model_profiles.parse_arguments(body[".cargo-checksum.json"].decode("utf-8"))
        if not {"files","package"}<=set(m)<={"files","package","$comment"} or not isinstance(m.get("$comment",""),str):raise ValueError("Unexpected checksum manifest fields.")
        hashes=m.get("files")
        if key in seen or key not in registry or m.get("package")!=registry[key] or not isinstance(hashes,dict) or set(hashes)!=set(body)-{".cargo-checksum.json"}:
            raise ValueError("Vendor manifest/lock mismatch.")
        for rel,expected in hashes.items():
            safe_rel(rel)
            if not isinstance(expected,str) or not HASH.fullmatch(expected) or hashlib.sha256(body[rel]).hexdigest()!=expected:
                raise ValueError("Vendored file checksum mismatch.")
        seen.add(key)
    if seen!=set(registry):raise ValueError("Vendored dependency set incomplete.")
    return len(seen)

def prepare(data):
    caps.exact(data,"root image_sha256 suite seconds")
    root=caps.root_path(data["root"])
    if not isinstance(data["image_sha256"],str) or not HASH.fullmatch(data["image_sha256"]) or data["suite"] not in ("lib","tests") or type(data["seconds"]) is not int or not 10<=data["seconds"]<=120:
        raise ValueError("Pinned image ID, fixed suite and deadline required.")
    files,digest,size,ident=read_tree(root);crates=validate_vendor(files)
    reviewed={"root":str(root),"root_identity":list(ident),"image_sha256":data["image_sha256"],"suite":data["suite"],"seconds":data["seconds"],"source_tree_sha256":digest,"files":len(files),"bytes":size,"vendored_crates":crates}
    return reviewed|{"approval":hashlib.sha256(caps.canonical(reviewed)).hexdigest()},files

def preview(data):
    r,_=prepare(data);return r|{"status":"review_ready","image_verified":False,"execution_performed":False}

def environment(w):
    config=w/"config"/"containers";config.mkdir(parents=True,mode=0o700)
    hooks=w/"hooks";hooks.mkdir(mode=0o700)
    (config/"mounts.conf").write_text("")
    (config/"containers.conf").write_text("[containers]\nenv_host = false\n[engine]\nhooks_dir = "+json.dumps([str(hooks)])+"\n")
    env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8","HOME":str(pathlib.Path.home()),"XDG_CONFIG_HOME":str(config.parent),"CONTAINERS_CONF":str(config/"containers.conf")}
    runtime=os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        if runtime!="/run/user/"+str(os.getuid()):raise ValueError("Expected local rootless runtime directory.")
        env["XDG_RUNTIME_DIR"]=runtime
    return env

def call(args,env,seconds=15):
    # Bound captured output without changing host Podman's file-size limit:
    # applying RLIMIT_FSIZE to Podman itself could affect shared storage DB
    # writes. Only the container receives its own per-file resource cap.
    p=subprocess.Popen([PODMAN,"--remote=false",*args],stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env)
    deadline=time.monotonic()+seconds;raw=bytearray()
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(p.stdout,selectors.EVENT_READ)
            while True:
                left=deadline-time.monotonic()
                if left<=0 or not sel.select(left):raise subprocess.TimeoutExpired(args,seconds)
                block=os.read(p.stdout.fileno(),8192)
                if not block:break
                raw.extend(block)
                if len(raw)>MAX_OUTPUT:raise ValueError("Podman output exceeded limit.")
        rc=p.wait(timeout=max(0.1,deadline-time.monotonic()))
        return rc,raw.decode("utf-8","strict")
    finally:
        if p.poll() is None:p.kill();p.wait(timeout=5)
        p.stdout.close()

SCRIPT=r'''
set -eu
test "$(id -u)" = 65534
test ! -w /snapshot
test ! -d /run/secrets || test -z "$(ls -A /run/secrets)"
test -z "$(awk 'NR>1 && $2=="00000000" {print}' /proc/net/route)"
for capability in CapEff CapPrm CapBnd; do
    test "$(awk -v key="$capability:" '$1==key {print $2}' /proc/self/status)" = 0000000000000000
done
test "$(awk '/^NoNewPrivs:/ {print $2}' /proc/self/status)" = 1
echo GLIMMER_CONTAINER_PREFLIGHT_OK
mkdir /tmp/proj
cp -R /snapshot/. /tmp/proj/
cd /tmp/proj
rustc --version
set +e
timeout "$1" cargo test --frozen "$2" --jobs 1 --no-fail-fast --color never -- --test-threads=1 >/tmp/result 2>&1
rc=$?
set -e
grep -E '^test result:' /tmp/result || true
printf '\nGLIMMER_DIAG_BEGIN\n'
tail -c 49152 /tmp/result
exit "$rc"
'''

def inspected(data,snapshot):
    if not isinstance(data,list) or len(data)!=1:raise ValueError("Unexpected container inspection.")
    c=data[0];host=c["HostConfig"];cfg=c["Config"];mounts=c["Mounts"]
    if not isinstance(mounts,list) or len(mounts)!=1:raise ValueError("Unexpected host mounts.")
    m=mounts[0]
    if m.get("Type")!="bind" or m.get("Source")!=str(snapshot) or m.get("Destination")!="/snapshot" or m.get("RW") is not False:
        raise ValueError("Unexpected snapshot mount.")
    if host.get("NetworkMode")!="none" or host.get("ReadonlyRootfs") is not True or host.get("Privileged") is not False or cfg.get("User")!="65534:65534":
        raise ValueError("Unexpected container security configuration.")
    if any(host.get(k)=="host" or str(host.get(k,"")).startswith("container:") for k in ("PidMode","IpcMode","UTSMode")):
        raise ValueError("Host/shared namespaces refused.")
    drops=host.get("CapDrop")
    if not isinstance(drops,list) or not drops or host.get("CapAdd") or not any("no-new-privileges" in x for x in host.get("SecurityOpt",[])):
        raise ValueError("Missing container security options.")
    if host.get("Memory")!=2048*1024*1024 or host.get("MemorySwap")!=2048*1024*1024 or host.get("PidsLimit")!=128 or host.get("NanoCpus")!=2_000_000_000:
        raise ValueError("Container resource limits unconfirmed.")

def container_run(w,snapshot,review):
    env=environment(w)
    rc,out=call(["info","--format","{{.Host.Security.Rootless}}"],env)
    if rc!=0 or out.strip()!="true":raise ValueError("Rootless local Podman required.")
    rc,out=call(["image","inspect","--format","{{.Id}}",review["image_sha256"]],env)
    if rc!=0 or out.strip().removeprefix("sha256:")!=review["image_sha256"]:raise ValueError("Pinned local image unavailable.")
    name="glimmer-cargo-"+uuid.uuid4().hex;cid=None
    args=["create","--name",name,"--label","com.glimmer.qa="+name,"--pull=never","--network=none","--read-only","--read-only-tmpfs=false",
          "--cap-drop=ALL","--security-opt=no-new-privileges","--user=65534:65534","--pid=private","--ipc=private","--uts=private",
          "--memory=2048m","--memory-swap=2048m","--cpus=2","--pids-limit=128","--ulimit=fsize=134217728:134217728",
          "--tmpfs=/tmp:rw,exec,nosuid,nodev,size=768m","--no-hosts","--volume",str(snapshot)+":/snapshot:ro,Z",
          "--workdir=/tmp","--log-driver=none","--no-healthcheck","--env","CARGO_NET_OFFLINE=true","--env","CARGO_HOME=/tmp/cargo-home","--env","CARGO_TARGET_DIR=/tmp/target","--entrypoint=/bin/sh",
          review["image_sha256"],"-ec",SCRIPT,"glimmer-cargo",str(review["seconds"]),"--"+review["suite"]]
    try:
        rc,out=call(args,env,30)
        if rc!=0 or not HASH.fullmatch(out.strip()):raise ValueError("Container creation unconfirmed.")
        cid=out.strip()
        rc,out=call(["inspect",cid],env)
        if rc!=0:raise ValueError("Container inspection unavailable.")
        inspected(json.loads(out),snapshot)
        rc,out=call(["start","--attach",cid],env,review["seconds"]+20)
        return rc,out
    finally:
        # If create was interrupted, only clean up a container bearing our
        # exact random ownership label. Never remove by name alone.
        if cid is None:
            code,value=call(["inspect","--type","container","--format","{{.Id}} {{index .Config.Labels \"com.glimmer.qa\"}}",name],env,8)
            fields=value.strip().split()
            if code==0 and len(fields)==2 and HASH.fullmatch(fields[0]) and fields[1]==name:cid=fields[0]
        if cid:
            rc,_=call(["rm","-f",cid],env,15)
            if rc!=0:raise ValueError("Owned test container cleanup unconfirmed.")

def classify(rc,text):
    if not isinstance(text,str) or text.count("GLIMMER_DIAG_BEGIN")!=1:raise ValueError("Cargo result incomplete.")
    prefix,diag=text.split("GLIMMER_DIAG_BEGIN",1)
    if not prefix.startswith("GLIMMER_CONTAINER_PREFLIGHT_OK\n") or prefix.count("GLIMMER_CONTAINER_PREFLIGHT_OK")!=1:
        raise ValueError("Container preflight unconfirmed.")
    rows=SUMMARY.findall(prefix);passed=sum(int(r[1]) for r in rows);failed=sum(int(r[2]) for r in rows)
    ignored=sum(int(r[3]) for r in rows);measured=sum(int(r[4]) for r in rows);filtered=sum(int(r[5]) for r in rows)
    ok=rc==0 and rows and passed>0 and not (failed or ignored or measured or filtered) and all(r[0]=="ok" for r in rows)
    return {"status":"tests_reported_pass" if ok else "failed_or_unconfirmed","reported_passed":passed,"reported_failed":failed,
            "reported_ignored":ignored,"reported_filtered":filtered,"diagnostics":diag[-12000:]}

def run(data,approval,*,confirm=False):
    if confirm is not True:raise ValueError("Explicit reviewed container execution required.")
    review,files=prepare(data)
    if not isinstance(approval,str) or not hmac.compare_digest(review["approval"],approval):raise ValueError("Reviewed snapshot changed.")
    with tempfile.TemporaryDirectory(prefix="glimmer-vendored-cargo-") as directory:
        w=pathlib.Path(directory);snapshot=w/"snapshot";snapshot.mkdir(mode=0o755)
        for rel,raw in files.items():
            p=snapshot.joinpath(*safe_rel(rel));p.parent.mkdir(parents=True,exist_ok=True,mode=0o755);p.write_bytes(raw);p.chmod(0o644)
        if read_tree(snapshot)[1]!=review["source_tree_sha256"]:raise ValueError("Isolated copy differs.")
        rc,out=container_run(w,snapshot,review)
        if read_tree(snapshot)[1]!=review["source_tree_sha256"]:raise ValueError("Isolated snapshot changed.")
        result=classify(rc,out)
    again,_=prepare(data)
    if again!=review:raise ValueError("Source changed during container execution.")
    return result|{"review":review,"independent_test_attestation":False,"production_actions_executed":False,"source_snapshot_rechecked":True}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("preview","run"));parser.add_argument("--approve");parser.add_argument("--confirm-execution",action="store_true")
    a=parser.parse_args()
    try:
        data=model_profiles.parse_arguments(bounded_input(5000))
        if a.action=="preview":
            if a.approve or a.confirm_execution:raise ValueError("Preview does not execute.")
            result=preview(data)
        else:result=run(data,a.approve,confirm=a.confirm_execution)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"] in ("review_ready","tests_reported_pass") else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError,subprocess.SubprocessError):
        print("Vendored Cargo QA refused or unconfirmed; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
