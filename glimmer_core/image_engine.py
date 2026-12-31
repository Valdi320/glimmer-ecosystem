"""Owner-approved single-image local SD CLI adapter; independent GPU sandbox and lease."""
import argparse,hashlib,json,os,pathlib,re,signal,stat,subprocess,sys,tempfile,time
from . import adopted_skills,code_qa,image_plan,model_profiles,runtime,secure_files,session_transfer
from .cli import bounded_input

MAX_ENGINE_FILES=128
MAX_ENGINE_BYTES=2*1024**3
MAX_WEIGHT_BYTES=16*1024**3
DEVICE_BASE=("/dev/nvidia0","/dev/nvidiactl","/dev/nvidia-uvm","/dev/nvidia-uvm-tools")

def identity(st):
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_mode)

def path_of(value):
    p=pathlib.Path(value)
    if not p.is_absolute() or ".." in p.parts:raise ValueError("Explicit absolute path required.")
    return p

def file_digest(path,maximum):
    with secure_files.directory_fd(path.parent) as parent:
        fd=os.open(path.name,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=parent)
        with os.fdopen(fd,"rb") as f:
            before=os.fstat(f.fileno())
            if not stat.S_ISREG(before.st_mode) or not 1<=before.st_size<=maximum:raise ValueError("Invalid pinned file.")
            h=hashlib.file_digest(f,"sha256").hexdigest()
            if identity(os.fstat(f.fileno()))!=identity(before):raise ValueError("File changed during hashing.")
        if identity(os.stat(path.name,dir_fd=parent,follow_symlinks=False))!=identity(before):
            raise ValueError("Pinned file replaced.")
    return h,identity(before)

def snapshot(root):
    entries=[];total=0
    with secure_files.directory_fd(root):pass
    for directory,dirs,files in os.walk(root,followlinks=False):
        for name in sorted(dirs+files):
            p=pathlib.Path(directory)/name
            st=p.lstat()
            if stat.S_ISDIR(st.st_mode):continue
            if not stat.S_ISREG(st.st_mode):raise ValueError("Engine tree contains symlink or special file.")
            total+=st.st_size
            entries.append((str(p.relative_to(root)),identity(st)))
            if len(entries)>MAX_ENGINE_FILES or total>MAX_ENGINE_BYTES or not st.st_size:
                raise ValueError("Engine tree exceeds bounds.")
    if not entries:raise ValueError("Empty engine tree.")
    return tuple(sorted(entries))

def configuration(config):
    if not isinstance(config,dict) or set(config)!={"engine","engine_sha256","weights"}:
        raise ValueError("Explicit engine tree and three pinned weights required.")
    engine=path_of(config["engine"])
    expected=config["engine_sha256"]
    if not isinstance(expected,str) or not adopted_skills.HASH.fullmatch(expected):raise ValueError("Invalid engine digest.")
    files=snapshot(engine)
    cli=engine/"sd-cli"
    if not os.access(cli,os.X_OK) or not any(name=="sd-cli" for name,_ in files):
        raise ValueError("Trusted sd-cli executable required.")
    h=hashlib.sha256()
    for rel,before in files:
        observed,fp=file_digest(engine/rel,MAX_ENGINE_BYTES)
        if fp!=before:raise ValueError("Engine changed.")
        h.update(rel.encode()+b"\0"+bytes.fromhex(observed))
    if h.hexdigest()!=expected or snapshot(engine)!=files:raise ValueError("Engine tree fingerprint mismatch.")
    weights=config["weights"]
    if not isinstance(weights,list) or len(weights)!=3:raise ValueError("Three exact model weight files required.")
    paths=[];fps=[]
    for i,w in enumerate(weights):
        if not isinstance(w,dict) or set(w)!={"path","sha256"} or not isinstance(w["sha256"],str) or not adopted_skills.HASH.fullmatch(w["sha256"]):
            raise ValueError("Weight fingerprint required.")
        p=path_of(w["path"])
        if p.suffix.lower()!=(".gguf" if i<2 else ".safetensors") or p in paths:
            raise ValueError("Select diffusion GGUF, text encoder GGUF and VAE safetensors.")
        observed,fp=file_digest(p,MAX_WEIGHT_BYTES)
        if observed!=w["sha256"]:raise ValueError("Weight fingerprint mismatch.")
        paths.append(p);fps.append(fp)
    return engine,files,paths,fps

def unchanged(bundle):
    engine,files,paths,fps=bundle
    if snapshot(engine)!=files or tuple(identity(p.lstat()) for p in paths)!=tuple(fps):
        raise ValueError("Engine or weights changed.")

def devices():
    # Narrow initial portable profile: one NVIDIA card and one DRM render node.
    raw=subprocess.check_output(["/usr/bin/nvidia-smi","--query-gpu=index","--format=csv,noheader,nounits"],text=True,timeout=5)
    if raw.strip()!="0":raise RuntimeError("Single NVIDIA GPU index 0 required.")
    dri=pathlib.Path("/dev/dri")
    render=sorted(dri.glob("renderD*"));cards=sorted(dri.glob("card*"))
    if len(render)!=1 or len(cards)!=1:raise RuntimeError("Exactly one DRM card/render node required.")
    selected=[pathlib.Path(x) for x in DEVICE_BASE]+render+cards
    for p in selected:
        if not stat.S_ISCHR(p.lstat().st_mode):raise ValueError("Unexpected GPU device.")
    return tuple(map(str,selected))

def command(plan,bundle,outdir,device_paths,reference=None):
    engine,_,weights,_=bundle
    params=plan["parameters"]
    if params["count"]!=1:raise ValueError("This adapter creates one candidate per run.")
    binds=[("/diffusion.gguf",weights[0]),("/encoder.gguf",weights[1]),("/vae.safetensors",weights[2])]
    args=["/usr/bin/prlimit",code_qa.limit_arg("fsize",32*1024**2),code_qa.limit_arg("nofile",256),"--",
          "/usr/bin/bwrap","--unshare-all","--die-with-parent","--new-session",
          "--ro-bind","/usr","/usr","--symlink","usr/bin","/bin","--symlink","usr/lib","/lib","--symlink","usr/lib64","/lib64",
          "--dev","/dev","--proc","/proc","--ro-bind","/sys","/sys","--dir","/etc","--dir","/home","--tmpfs","/tmp","--dir","/dev/dri"]
    for p in device_paths:args+=["--dev-bind",p,p]
    args+=["--ro-bind",str(engine),"/engine"]
    for dest,path in binds:args+=["--ro-bind",str(path),dest]
    args+=["--bind",str(outdir),"/out"]
    if reference is not None:args+=["--ro-bind",str(reference),"/reference.png"]
    args+=["--chdir","/out","--clearenv","--setenv","HOME","/tmp","--setenv","PATH","/usr/bin",
           "--setenv","LD_LIBRARY_PATH","/engine","--setenv","LANG","C.UTF-8","/engine/sd-cli",
           "--diffusion-model","/diffusion.gguf","--llm","/encoder.gguf","--vae","/vae.safetensors","--cfg-scale","1.0"]
    if plan["backend"]=="flux2-klein":args+=["--sampling-method","euler","--scheduler","flux2"]
    if reference is not None:args+=["-r","/reference.png"]
    return args+["-p",plan["prompt"],"-o","/out/foto.png","-W",str(params["width"]),"-H",str(params["height"]),
                 "--steps",str(params["steps"]),"--seed",str(params["seed"]),"--batch-count","1"]

def save(parent,p,identity_before,raw):
    def recheck():
        with secure_files.directory_fd(p.parent) as current:
            if session_transfer.destination_identity(current)!=identity_before:raise ValueError("Destination changed.")
    gid=os.fstat(parent).st_gid if os.fstat(parent).st_mode&0o2000 else os.getegid()
    secure_files.patch_create_at(parent,p.name,raw,gid,image_plan.MAX_PNG,recheck)
    check,st=secure_files.read_at(parent,p.name,image_plan.MAX_PNG,private=True,with_stat=True)
    if check!=raw or st.st_nlink!=1:raise ValueError("Candidate creation unconfirmed.")
    recheck()

def generate(spec,approval,config,*,state,candidate,reference=None,confirm=False,seconds=150,ram_mib=8192,block_process=()):
    if confirm is not True:raise ValueError("Explicit local GPU execution and creation required.")
    plan=image_plan.plan(spec)
    if approval!=plan["plan_sha256"] or spec["count"]!=1:raise ValueError("Reviewed single-image plan required.")
    if type(seconds) is not int or not 15<=seconds<=150 or type(ram_mib) is not int or not 8192<=ram_mib<=65536:
        raise ValueError("Explicit bounded GPU time/RAM required.")
    if any(not isinstance(n,str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}",n) for n in block_process):
        raise ValueError("Invalid blocked process.")
    p=path_of(candidate)
    if p.suffix.lower()!=".png":raise ValueError("Select new PNG candidate path.")
    ref_bytes=None
    if spec["mode"]=="edit":
        if reference is None:raise ValueError("Explicit reference required.")
        ref_bytes=image_plan.png_bytes(reference)
        ref=image_plan.decode_png(ref_bytes,generated=False)
        if ref["sha256"]!=spec["reference_sha256"]:raise ValueError("Reference changed.")
    elif reference is not None:raise ValueError("Unexpected reference.")
    with secure_files.directory_fd(p.parent) as parent:
        identity_before=session_transfer.destination_identity(parent)
        secure_files.patch_require_absent(parent,p.name)
        bundle=configuration(config)
        device_paths=devices()
        required=11264 if plan["backend"]=="flux2-klein" else 10240
        blocked_names=tuple(set(block_process)|{"Bannerlord.exe","Kenshi_x64.exe","MeitouClient"})
        sample=lambda:runtime.read_sample("cuda",0,blocked_names)
        with runtime.runtime_lock(path_of(state)):
            samples=[]
            for _ in range(6):
                samples.append(sample());time.sleep(1)
            reason=runtime.preflight(samples,"cuda",ram_mib,required)
            if reason:raise RuntimeError(reason)
            unchanged(bundle)
            with tempfile.TemporaryDirectory(prefix="glimmer-image-engine-") as directory:
                work=pathlib.Path(directory);out=work/"out";out.mkdir(mode=0o700)
                refpath=None
                if ref_bytes is not None:
                    refpath=work/"reference.png";refpath.write_bytes(ref_bytes);refpath.chmod(0o600)
                args=command(plan,bundle,out,device_paths,refpath)
                stopped=[False]
                def mark(*_):stopped[0]=True
                old={sig:signal.signal(sig,mark) for sig in (signal.SIGINT,signal.SIGTERM)}
                try:
                    with tempfile.TemporaryFile() as logs:
                        child=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=logs,stderr=subprocess.STDOUT,start_new_session=True,
                                               env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"})
                        rc,reason=runtime.supervise(child,sample,samples[-1].swap_used_kib,"cuda",lambda:stopped[0],time.monotonic()+seconds)
                    if stopped[0] or reason or rc!=0:raise RuntimeError("Local image engine failed, stopped or unconfirmed.")
                finally:
                    for sig,handler in old.items():signal.signal(sig,handler)
                unchanged(bundle)
                if [f.name for f in out.iterdir()]!=["foto.png"]:raise ValueError("Unexpected or incomplete engine output.")
                raw=image_plan.png_bytes(str(out/"foto.png"))
                observation=image_plan.decode_png(raw,size=spec["size"])
                if ref_bytes is not None and hashlib.sha256(ref_bytes).hexdigest()==observation["sha256"]:
                    raise ValueError("Unchanged reference.")
                if ref_bytes is not None and hashlib.sha256(image_plan.png_bytes(reference)).hexdigest()!=spec["reference_sha256"]:
                    raise ValueError("Original reference changed.")
                save(parent,p,identity_before,raw)
    return {"status":"observed_local_image_candidate_created","plan_sha256":approval,"backend":plan["backend"],
            "artifact":observation,"engine_sha256":config["engine_sha256"],"weight_sha256":[w["sha256"] for w in config["weights"]],
            "candidate":str(p),"visual_quality_certified":False,"exact_lettering_certified":False,
            "network_enabled":False,"production_assets_replaced":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ("approve","runtime-config","state-dir","candidate"):parser.add_argument("--"+k,required=True)
    parser.add_argument("--reference");parser.add_argument("--confirm",action="store_true",required=True)
    parser.add_argument("--seconds",type=int,default=150);parser.add_argument("--ram-mib",type=int,default=8192)
    parser.add_argument("--block-process",action="append",default=[])
    a=parser.parse_args()
    try:
        cfg=path_of(a.runtime_config)
        with secure_files.directory_fd(cfg.parent) as parent:
            raw=secure_files.read_at(parent,cfg.name,16000,private=True)
        config=model_profiles.parse_arguments(raw.decode("utf-8"))
        spec=model_profiles.parse_arguments(bounded_input(16000))
        result=generate(spec,a.approve,config,state=a.state_dir,candidate=a.candidate,reference=a.reference,
                        confirm=a.confirm,seconds=a.seconds,ram_mib=a.ram_mib,block_process=a.block_process)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,UnicodeError,RecursionError,OverflowError,subprocess.SubprocessError):
        print("Local image generation refused or unconfirmed; inspect candidate before retry.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
