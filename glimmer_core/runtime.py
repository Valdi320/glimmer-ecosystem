import argparse, contextlib, dataclasses, fcntl, json, os, pathlib, re, signal, socket, stat, subprocess, sys, time
from . import secure_files,runtime_fifo

# Portable adapter of the installed launcher resource thresholds.
KIB = 1024
MIB = 1024 * KIB

@dataclasses.dataclass(frozen=True)
class Sample:
    available_kib: int
    swap_used_kib: int
    free_mib: int = 0
    utilization: int = 0
    blocked_process: bool = False

def meminfo(text):
    vals = {}
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        if sep and key in ("MemAvailable", "SwapTotal", "SwapFree"):
            if key in vals: raise ValueError("Duplicate memory field.")
            parts = value.split()
            if len(parts) != 2 or parts[1] != "kB" or not parts[0].isdigit():
                raise ValueError("Invalid memory field.")
            vals[key] = int(parts[0])
    if set(vals) != {"MemAvailable","SwapTotal","SwapFree"} or vals["SwapFree"] > vals["SwapTotal"]:
        raise ValueError("Incomplete memory reading.")
    return vals["MemAvailable"], vals["SwapTotal"]-vals["SwapFree"]

def gpu_sample(text):
    lines = text.strip().splitlines()
    if len(lines) != 1: raise ValueError("Exactly one NVIDIA GPU must be selected.")
    fields = [v.strip() for v in lines[0].split(",")]
    if len(fields)!=2 or any(not v.isdecimal() for v in fields): raise ValueError("Invalid NVIDIA reading.")
    free, utilization = map(int, fields)
    if not 0 <= utilization <= 100: raise ValueError("Invalid utilization.")
    return free,utilization

def preflight(samples, backend, ram_required_mib, vram_required_mib):
    if len(samples) != 6: return "Six stable resource readings are required."
    if any(x.blocked_process for x in samples): return "A blocked process is running."
    if any(x.available_kib < ram_required_mib*KIB for x in samples): return "Insufficient available RAM."
    if max(x.swap_used_kib for x in samples)-min(x.swap_used_kib for x in samples)>64*KIB: return "Swap is not stable."
    if backend=="cuda" and any(x.free_mib<vram_required_mib or x.utilization>25 for x in samples) : return "GPU busy or insufficient free VRAM."
    return ""

def stop_reason(sample, swap_start_kib, backend):
    reasons=[]
    # Original installed stop conditions, with explicit CPU mode.
    if sample.available_kib < 2097152: reasons.append("RAM available below 2048 MiB")
    if sample.swap_used_kib > swap_start_kib+524288: reasons.append("swap grew by more than 512 MiB")
    if sample.blocked_process: reasons.append("blocked process is running")
    if backend=="cuda" and sample.free_mib < 512: reasons.append("free VRAM below 512 MiB")
    return "; ".join(reasons)

def blocked(names):
    if not names: return False
    wanted=set(names)
    for path in pathlib.Path("/proc").iterdir():
        if not path.name.isdigit(): continue
        try:
            if (path/"comm").read_text().strip() in wanted: return True
        except (OSError, UnicodeError): pass
    return False

def read_sample(backend,index,names):
    available,swap=meminfo(pathlib.Path("/proc/meminfo").read_text())
    free=util=0
    if backend=="cuda":
        data=subprocess.check_output(["nvidia-smi","--id="+str(index),"--query-gpu=memory.free,utilization.gpu","--format=csv,noheader,nounits"],text=True,timeout=5)
        free,util=gpu_sample(data)
    return Sample(available,swap,free,util,blocked(names))

@contextlib.contextmanager
def runtime_lock(path):
    # Explicit, private, per-user cooperating lock. No lock removal or force.
    with secure_files.directory_fd(pathlib.Path(path).absolute()) as parent:
        d=os.fstat(parent)
        if d.st_uid!=os.getuid() or d.st_mode&0o077: raise ValueError("Runtime state directory must be private and user-owned.")
        fd=os.open(".runtime.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600,dir_fd=parent)
        try:
            s=os.fstat(fd)
            if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_uid!=os.getuid() or s.st_mode&0o077:raise ValueError("Unsafe runtime lock.")
            try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise RuntimeError("Another cooperating runtime owns the lock.")
            s2=os.stat(".runtime.lock",dir_fd=parent,follow_symlinks=False)
            if (s.st_dev,s.st_ino)!=(s2.st_dev,s2.st_ino):raise ValueError("Runtime lock was replaced.")
            yield parent
        finally:os.close(fd)

def trusted_file(value, suffix=None, executable=False):
    p=pathlib.Path(value).expanduser().resolve(strict=True)
    if not p.is_file() or (suffix and p.suffix.lower()!=suffix) or (executable and not os.access(p,os.X_OK)):
        raise ValueError("Explicit trusted file required.")
    return p

def private_key_file(value):
    p=pathlib.Path(value).expanduser().absolute()
    with secure_files.directory_fd(p.parent) as parent:
        key,st=secure_files.read_at(parent,p.name,4096,private=True,with_stat=True)
    if st.st_nlink!=1 or not re.fullmatch(rb"[A-Za-z0-9._~-]{16,256}\n?",key):raise ValueError("Private one-line API key required.")
    return p

def command(engine,model,key,port,alias,context,backend,profile,draft=None):
    if not 1024<=port<=65535 or not 2048<=context<=131072 or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}",alias):
        raise ValueError("Invalid endpoint, alias or context.")
    cmd=[str(engine),"-m",str(model),"--alias",alias,"--host","127.0.0.1","--port",str(port),
         "--api-key-file",str(key),"--no-webui","-np","1","-c",str(context),"-ngl","99" if backend=="cuda" else "0","--jinja"]
    if profile=="dflash2":
        if backend!="cuda" or draft is None or context!=32768:raise ValueError("DFlash2 profile requires CUDA, draft model and 32K context.")
        # Same optional flags used in the installed, tested Glimmer llama.cpp profile.
        cmd += ["-b","512","-ub","256","-fa","on","-ctk","q4_0","-ctv","q4_0","-ngld","99","--fit","off",
                "-ctkd","q4_0","-ctvd","q4_0","--no-context-shift","--no-mmproj","--backend-sampling","--reasoning-effort","medium",
                "--model-draft",str(draft),"--spec-type","draft-dflash2","--spec-draft-n-max","15"]
    elif profile!="standard" or draft is not None:raise ValueError("Unknown or conflicting profile.")
    return cmd

def supervise(child,sampler,swap_start,backend,should_stop,deadline,interval=2):
    reason="";rc=None
    try:
        while child.poll() is None:
            if should_stop():break
            if time.monotonic()>=deadline:
                reason="runtime time budget exhausted";break
            try:reason=stop_reason(sampler(),swap_start,backend)
            except (OSError,ValueError,subprocess.SubprocessError):reason="resource monitor unavailable"
            if reason:break
            time.sleep(interval)
        rc=child.poll()
    finally:
        if child.poll() is None:
            child.terminate()
            try:child.wait(timeout=8)
            except subprocess.TimeoutExpired:child.kill();child.wait()
    return (75 if reason else (rc if rc is not None else 0)),reason

def run(args):
    if args.backend=="cuda" and args.min_vram_mib < 1024: raise ValueError("Explicit CUDA VRAM requirement of at least 1024 MiB required.")
    if not 8192<=args.min_ram_mib<=1048576 or not 1<=args.seconds<=43200:raise ValueError("Invalid RAM/time limit.")
    if args.index<0 or args.index>127 or any(not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}",x) for x in args.block_process):
        raise ValueError("Invalid GPU index or process names.")
    engine=trusted_file(args.engine,executable=True)
    if engine.name!="llama-server":raise ValueError("Use an explicitly trusted llama-server executable.")
    model=trusted_file(args.model,".gguf")
    draft=trusted_file(args.draft,".gguf") if args.draft else None
    key=private_key_file(args.key_file)
    state=pathlib.Path(args.state_dir).expanduser().absolute()
    libs=[pathlib.Path(x).expanduser().resolve(strict=True) for x in args.library_dir]
    if any(not x.is_dir() for x in libs):raise ValueError("Explicit library directories must exist.")
    cmd=command(engine,model,key,args.port,args.alias,args.context,args.backend,args.profile,draft)
    ram_required=max(args.min_ram_mib, (model.stat().st_size+MIB-1)//MIB+2048 if args.backend=="cpu" else 8192)
    queue_dir=getattr(args,"queue_dir",None)
    queue_wait=getattr(args,"queue_wait",None)
    if queue_wait is not None and not queue_dir:raise ValueError("Queue wait requires an explicit queue directory.")
    if queue_dir and pathlib.Path(queue_dir).expanduser().resolve()==state.resolve():raise ValueError("Queue and engine state directories must be separate.")
    sample=lambda:read_sample(args.backend,args.index,args.block_process)
    stop=[False]
    def mark(*_):stop[0]=True
    old_sig={s:signal.signal(s,mark) for s in (signal.SIGINT,signal.SIGTERM)}
    try:
        turn=runtime_fifo.lease(queue_dir,queue_wait if queue_wait is not None else 60,lambda:stop[0]) if queue_dir else contextlib.nullcontext(None)
        if queue_dir:print("Waiting for shared runtime FIFO.",flush=True)
        with turn as ticket, runtime_lock(state) as parent:
            if ticket is not None:print("Granted cooperative runtime ticket "+str(ticket.number)+".",flush=True)
            samples=[]
            for _ in range(6):
                if stop[0]:return 0
                samples.append(sample());time.sleep(1)
            reason=preflight(samples,args.backend,ram_required,args.min_vram_mib)
            if reason:raise RuntimeError(reason)
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
                try:probe.bind(("127.0.0.1",args.port))
                except OSError:raise RuntimeError("Local port already occupied.")
            # Log only in explicit private state. No inherited API keys or personal configuration.
            logname="engine-"+str(time.time_ns())+".log"
            fd=os.open(logname,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=parent)
            env={"PATH":"/usr/bin:/bin","HOME":str(state),"XDG_CACHE_HOME":str(state),"LANG":"C.UTF-8"}
            if libs:env["LD_LIBRARY_PATH"]=":".join(map(str,libs))
            env["CUDA_VISIBLE_DEVICES"]=str(args.index) if args.backend=="cuda" else ""
            if args.profile=="dflash2":env["LLAMA_ARG_LOAD_MODE"]="none"
            print("Starting owned local server at http://127.0.0.1:"+str(args.port)+"; private engine log created.",flush=True)
            with os.fdopen(fd,"wb") as log:
                p=subprocess.Popen(cmd,env=env,cwd=state,stdin=subprocess.DEVNULL,stdout=log,stderr=log)
                try:rc,reason=supervise(p,sample,samples[-1].swap_used_kib,args.backend,lambda:stop[0],time.monotonic()+args.seconds)
                finally:
                    if ticket is not None:
                        try:
                            if p.poll() is None:ticket.retain()
                        except BaseException:
                            ticket.retain();raise
            if reason:print("Stopped for resource protection: "+reason,file=sys.stderr)
            return rc
    finally:
        for signum,handler in old_sig.items():signal.signal(signum,handler)

def main():
    parser=argparse.ArgumentParser(description="Explicit local llama-server launcher with a cooperative runtime lock and resource guards.")
    sub=parser.add_subparsers(dest="action",required=True)
    info=sub.add_parser("inspect")
    info.add_argument("--backend",choices=("cpu","cuda"),default="cpu");info.add_argument("--index",type=int,default=0)
    q=sub.add_parser("queue-status");q.add_argument("--queue-dir",required=True)
    p=sub.add_parser("serve")
    p.add_argument("--engine",required=True);p.add_argument("--model",required=True);p.add_argument("--key-file",required=True);p.add_argument("--state-dir",required=True)
    p.add_argument("--backend",choices=("cpu","cuda"),default="cpu");p.add_argument("--index",type=int,default=0)
    p.add_argument("--profile",choices=("standard","dflash2"),default="standard");p.add_argument("--draft")
    p.add_argument("--port",type=int,default=18119);p.add_argument("--alias",default="local-model");p.add_argument("--context",type=int,default=32768)
    p.add_argument("--min-vram-mib",type=int,default=0);p.add_argument("--min-ram-mib",type=int,default=8192);p.add_argument("--seconds",type=int,default=43200)
    p.add_argument("--library-dir",action="append",default=[]);p.add_argument("--block-process",action="append",default=[])
    p.add_argument("--queue-dir");p.add_argument("--queue-wait",type=int)
    args=parser.parse_args()
    try:
        if args.action=="inspect":
            print(json.dumps(dataclasses.asdict(read_sample(args.backend,args.index,[]))));return 0
        if args.action=="queue-status":
            with runtime_fifo.Queue(args.queue_dir) as queue:print(json.dumps(queue.status()))
            return 0
        return run(args)
    except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as e:
        print("Runtime refused or stopped: "+type(e).__name__+": "+str(e)[:300],file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
