"""Bounded offline source laboratory; never falls back to host execution."""
import hashlib
import json
import os
import pathlib
import re
import resource
import signal
import subprocess
import tempfile
import time
import uuid
from . import secure_files

SYSTEM=pathlib.Path("/usr/bin")
REQUIRED=("systemd-run","systemctl","bwrap","prlimit","python3")
SOURCES={"python":"main.py","rust":"main.rs","c":"main.c","cpp":"main.cpp"}
MAX_SOURCE=80_000
MAX_INPUT=32_000
MAX_OUTPUT=32_000
MAX_CASES=8
MAX_TIMEOUT=10
MAX_COMPILE_TIMEOUT=20
ARTIFACT_LIMIT=8*1024*1024
PREFLIGHT="""import os,sys
assert os.environ.get('HOME')=='/tmp'
assert not os.listdir('/home')
assert not os.path.exists('/run/user')
assert not os.path.exists('/dev/dri')
assert not os.path.exists('/dev/nvidia0')
assert os.readlink('/proc/self/ns/net')!=sys.argv[1]
assert os.readlink('/proc/self/ns/pid')!=sys.argv[2]
assert os.statvfs('/usr').f_flag & os.ST_RDONLY
for optional in ('/opt/rust','/opt/zig','/opt/clangd','/opt/node','/opt/typescript','/opt/go','/opt/graphify-python','/opt/graphify-packages','/opt/rust-analyzer','/opt/bob','/opt/sculta','/opt/muslin','/opt/ferracotta','/opt/proof-solver','/etc/fonts','/opt/e5-python','/opt/e5-packages','/opt/e5/model.onnx','/opt/e5/tokenizer.json','/opt/adopted-binary','/opt/benchmark-program','/opt/adopted-bundle','/opt/clang-toolchain'):
 if os.path.exists(optional): assert os.statvfs(optional).f_flag & os.ST_RDONLY
print('GLIMMER_SANDBOX_OK')
"""
PY_CHECK="import pathlib; compile(pathlib.Path('/work/main.py').read_text(encoding='utf-8'),'/work/main.py','exec')"


def limit_arg(name,soft,hard=None):
    """Original laboratory invariant: never raise inherited resource limits."""
    current,maximum=resource.getrlimit(getattr(resource,'RLIMIT_'+name.upper()))
    if current!=resource.RLIM_INFINITY:soft=min(soft,current)
    if hard is None:return f'--{name}={soft}'
    if maximum!=resource.RLIM_INFINITY:hard=min(hard,maximum)
    return f'--{name}={min(soft,hard)}:{hard}'


def safe_text(v,limit=MAX_SOURCE):
    if not isinstance(v,str) or len(v.encode("utf-8"))>limit or "\0" in v:
        raise ValueError("Invalid or oversized text.")
    return v


def validate(spec):
    if not isinstance(spec,dict) or not {"language","source","mode"}<=set(spec)<={"language","source","mode","cases","timeout","standard"}:
        raise ValueError("Invalid specification fields.")
    lang=spec["language"];mode=spec["mode"]
    if lang not in SOURCES or mode not in ("compile","test"):
        raise ValueError("Unsupported language or mode.")
    if not safe_text(spec["source"]).strip():raise ValueError("Empty source.")
    timeout=spec.get("timeout",5)
    if type(timeout) is not int or not 1<=timeout<=MAX_TIMEOUT:raise ValueError("Invalid timeout.")
    allowed={"python":{None},"rust":{"2018","2021","2024"},"c":{"c11","c17","c23"},"cpp":{"c++17","c++20","c++23"}}
    standard=spec.get("standard",{"python":None,"rust":"2024","c":"c17","cpp":"c++20"}[lang])
    if standard not in allowed[lang]:raise ValueError("Unsupported standard.")
    cases=spec.get("cases",[])
    if not isinstance(cases,list) or len(cases)>MAX_CASES or (mode=="test" and not cases) or (mode=="compile" and cases):
        raise ValueError("Compile requires no cases; test requires one to eight cases.")
    for case in cases:
        if not isinstance(case,dict) or set(case)!={"stdin","expected_stdout"}:
            raise ValueError("Each case requires stdin and expected_stdout.")
        safe_text(case["stdin"],MAX_INPUT);safe_text(case["expected_stdout"],MAX_OUTPUT)
    return dict(spec,timeout=timeout,standard=standard,cases=cases)


def trusted_rust_toolchain(path):
    if path is None:return None
    p=pathlib.Path(path)
    if not p.is_absolute() or ".." in p.parts or not re.fullmatch(r"(?:[0-9]+\.[0-9]+\.[0-9]+|stable|beta|nightly(?:-[0-9]{4}-[0-9]{2}-[0-9]{2})?)-[a-z0-9_-]+",p.name):
        raise ValueError("Select an explicit trusted Rust toolchain directory.")
    with secure_files.directory_fd(p):
        binary=p/"bin/rustc"
        if binary.is_symlink() or not binary.is_file() or not os.access(binary,os.X_OK) or not (p/"lib/rustlib").is_dir():
            raise ValueError("Not a recognized Rust toolchain.")
    return p


def trusted_zig_toolchain(path):
    if path is None:return None
    p=pathlib.Path(path)
    arch=os.uname().machine
    if not p.is_absolute() or ".." in p.parts or not re.fullmatch(r"zig-"+re.escape(arch)+r"-linux-[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?",p.name):
        raise ValueError("Select exact trusted Zig release directory.")
    with secure_files.directory_fd(p):
        binary=p/"zig"
        if binary.is_symlink() or not binary.is_file() or not os.access(binary,os.X_OK):
            raise ValueError("Invalid Zig executable.")
        for part in ("lib/std","lib/libc","lib/libcxx"):
            with secure_files.directory_fd(p/part):pass
    return p

# Fixed trusted shim translating the rustc linker invocation into Zig's C
# frontend; never user/model-generated, no shell, inside the sandbox only.
ZIG_LINKER = "#!/usr/bin/python3 -I\nimport os,sys\nos.execv('/opt/zig/zig', ['/opt/zig/zig', 'cc', *sys.argv[1:]])\n"


def check_dependencies():
    missing=[name for name in REQUIRED if not (SYSTEM/name).is_file() or not os.access(SYSTEM/name,os.X_OK)]
    if missing:raise RuntimeError("Sandbox prerequisites missing: "+", ".join(missing))


def isolated_command(work,unit,argv,*,writable=False,rust=None,zig=None,clangd=None,node=None,typescript=None,go=None,graphify=None,rust_analyzer=None,bob=None,sculta=None,muslin=None,ferracotta=None,proof_solver=None,system_fonts=False,embedding=None,adopted=None,benchmark_program=None,adopted_bundle=None,clang_toolchain=None):
    # Original fixed argv, namespaces, private HOME, clean env and capped scope;
    # all mounts are explicit and /dev is synthetic (no GPU devices).
    # Go's standard runtime archive can exceed the existing per-file
    # cap. Only its compile phase receives a bounded intermediate allowance;
    # all execution phases and final binary checks retain the original limit.
    intermediate_limit=16*1024*1024 if go is not None and writable else ARTIFACT_LIMIT
    cmd=[str(SYSTEM/"prlimit"),limit_arg("cpu",20,25),limit_arg("fsize",intermediate_limit),
         limit_arg("nofile",128),"--",str(SYSTEM/"systemd-run"),"--user","--scope","--quiet",
         "--expand-environment=no","--unit="+unit,"-p","MemoryMax=768M","-p","MemorySwapMax=0",
         "-p","TasksMax=32","-p","CPUQuota=100%","--",
         str(SYSTEM/"bwrap"),"--unshare-all","--die-with-parent","--new-session",
         "--ro-bind","/usr","/usr","--symlink","usr/bin","/bin",
         "--symlink","usr/lib","/lib","--symlink","usr/lib64","/lib64",
         "--dev","/dev","--proc","/proc","--tmpfs","/tmp","--dir","/home","--dir","/etc",
         "--dir","/opt","--bind" if writable else "--ro-bind",str(work),"/work",
         "--chdir","/work","--clearenv","--setenv","HOME","/tmp",
         "--setenv","PATH","/usr/bin","--setenv","LANG","C.UTF-8"]
    if rust is not None:cmd+=["--ro-bind",str(rust),"/opt/rust"]
    if zig is not None:
        # Keep Zig's internal thread pools within existing task/CPU limits.
        # Pin child affinity rather than weaken sandbox quotas.
        taskset=SYSTEM/"taskset"
        cpus=os.sched_getaffinity(0)
        if not taskset.is_file() or not cpus:raise RuntimeError("Zig requires a bounded CPU affinity.")
        i=cmd.index(str(SYSTEM/"bwrap"))
        cmd[i:i]=[str(taskset),"--cpu-list",str(min(cpus))]
        cmd+=["--ro-bind",str(zig),"/opt/zig","--setenv","ZIG_LOCAL_CACHE_DIR","/tmp/zig-local",
              "--setenv","ZIG_GLOBAL_CACHE_DIR","/tmp/zig-global"]
    if clangd is not None:cmd+=["--ro-bind",str(clangd),"/opt/clangd"]
    if node is not None:cmd+=["--ro-bind",str(node),"/opt/node"]
    if typescript is not None:cmd+=["--ro-bind",str(typescript),"/opt/typescript"]
    if go is not None:
        cmd+=["--ro-bind",str(go),"/opt/go","--setenv","GOROOT","/opt/go","--setenv","GOTOOLCHAIN","local","--setenv","GOPROXY","off","--setenv","GOSUMDB","off","--setenv","GOENV","off","--setenv","GO111MODULE","off","--setenv","CGO_ENABLED","0","--setenv","GOMAXPROCS","1","--setenv","GOPATH","/tmp/gopath","--setenv","GOCACHE","/tmp/go-cache","--setenv","GOMODCACHE","/tmp/gomodcache"]
    if graphify is not None:
        python_root,packages=graphify
        cmd+=["--ro-bind",str(python_root),"/opt/graphify-python","--ro-bind",str(packages),"/opt/graphify-packages"]
    if rust_analyzer is not None:
        taskset=SYSTEM/"taskset";cpus=os.sched_getaffinity(0)
        if not taskset.is_file() or not cpus:raise RuntimeError("Rust Analyzer requires bounded CPU affinity.")
        i=cmd.index(str(SYSTEM/"bwrap"))
        cmd[i:i]=[str(taskset),"--cpu-list",str(min(cpus))]
        cmd+=["--ro-bind",str(rust_analyzer),"/opt/rust-analyzer","--setenv","PATH","/opt/rust/bin:/usr/bin","--setenv","CARGO_NET_OFFLINE","true","--setenv","CARGO_HOME","/tmp/cargo-home"]
    if bob is not None:cmd+=["--ro-bind",str(bob),"/opt/bob"]
    if sculta is not None:cmd+=["--ro-bind",str(sculta),"/opt/sculta"]
    if muslin is not None:cmd+=["--ro-bind",str(muslin),"/opt/muslin","--setenv","RAYON_NUM_THREADS","1"]
    if ferracotta is not None:cmd+=["--ro-bind",str(ferracotta),"/opt/ferracotta","--setenv","XDG_DATA_HOME","/tmp","--setenv","XDG_CONFIG_HOME","/tmp","--setenv","XDG_CACHE_HOME","/tmp"]
    if proof_solver is not None:cmd+=["--ro-bind",str(proof_solver),"/opt/proof-solver"]
    if system_fonts is True:
        if not pathlib.Path("/etc/fonts").is_dir():raise RuntimeError("System font configuration unavailable.")
        cmd+=["--ro-bind","/etc/fonts","/etc/fonts"]
    if embedding is not None:
        python_root,packages,model,tokenizer=embedding
        cmd+=["--ro-bind",str(python_root),"/opt/e5-python","--ro-bind",str(packages),"/opt/e5-packages","--dir","/opt/e5","--ro-bind",str(model),"/opt/e5/model.onnx","--ro-bind",str(tokenizer),"/opt/e5/tokenizer.json","--setenv","OMP_NUM_THREADS","1","--setenv","OPENBLAS_NUM_THREADS","1","--setenv","TOKENIZERS_PARALLELISM","false"]
    if adopted is not None:cmd+=["--ro-bind",str(adopted),"/opt/adopted-binary"]
    if benchmark_program is not None:cmd+=["--ro-bind",str(benchmark_program),"/opt/benchmark-program"]
    if adopted_bundle is not None:cmd+=["--ro-bind",str(adopted_bundle),"/opt/adopted-bundle"]
    if clang_toolchain is not None:cmd+=["--ro-bind",str(clang_toolchain),"/opt/clang-toolchain","--setenv","PATH","/opt/clang-toolchain/bin:/usr/bin"]
    return cmd+["--",*argv]


def run_isolated(work,argv,*,stdin="",timeout=5,writable=False,rust=None,zig=None,clangd=None,node=None,typescript=None,go=None,graphify=None,rust_analyzer=None,bob=None,sculta=None,muslin=None,ferracotta=None,proof_solver=None,system_fonts=False,embedding=None,adopted=None,benchmark_program=None,adopted_bundle=None,clang_toolchain=None,label="phase"):
    safe_text(stdin,MAX_INPUT)
    unit="glimmer-qa-"+uuid.uuid4().hex+".scope"
    cmd=isolated_command(work,unit,argv,writable=writable,rust=rust,zig=zig,clangd=clangd,node=node,typescript=typescript,go=go,graphify=graphify,rust_analyzer=rust_analyzer,bob=bob,sculta=sculta,muslin=muslin,ferracotta=ferracotta,proof_solver=proof_solver,system_fonts=system_fonts,embedding=embedding,adopted=adopted,benchmark_program=benchmark_program,adopted_bundle=adopted_bundle,clang_toolchain=clang_toolchain)
    started=time.monotonic()
    with tempfile.TemporaryFile() as output:
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=output,stderr=subprocess.STDOUT,start_new_session=True)
        expired=False
        try:p.communicate(stdin.encode("utf-8"),timeout=timeout)
        except subprocess.TimeoutExpired:
            expired=True
            try:
                subprocess.run([str(SYSTEM/"systemctl"),"--user","stop",unit],stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL,timeout=3,check=False)
            except (OSError,subprocess.TimeoutExpired):pass
            try:os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            p.wait(timeout=3)
        output.seek(0)
        data=output.read(MAX_OUTPUT+1)
    truncated=len(data)>MAX_OUTPUT
    try:out=data[:MAX_OUTPUT].decode("utf-8")
    except UnicodeDecodeError:out=data[:MAX_OUTPUT].decode("utf-8","replace");truncated=True
    return {"phase":label,"returncode":124 if expired else p.returncode,"timeout":expired,
            "seconds":round(time.monotonic()-started,3),"output":out,"output_incomplete":truncated}


def commands(spec,rust,zig=None):
    lang=spec["language"];st=spec["standard"];mode=spec["mode"]
    if lang=="python":
        return ["/usr/bin/python3","-I","-B","-c",PY_CHECK],["/usr/bin/python3","-I","-B","/work/main.py"]
    if lang=="rust":
        compiler="/opt/rust/bin/rustc" if rust else "/usr/bin/rustc"
        if not rust and not (SYSTEM/"rustc").is_file():raise RuntimeError("Rust compiler not installed; select a trusted toolchain explicitly.")
        command=[compiler,"--edition="+st,"-C","debuginfo=0","main.rs"]
        if mode=="compile":command+=["--crate-type=lib","--emit=metadata","-o","program.rmeta"]
        else:
            if zig:command+=["-C","linker=/work/zig-linker","-C","linker-flavor=gcc"]
            elif not any((SYSTEM/name).is_file() for name in ("cc","gcc")):raise RuntimeError("Rust linked test requires a system C linker driver or explicit Zig toolchain.")
            command+=["-o","program"]
    else:
        binary="gcc" if lang=="c" else "g++"
        if zig:
            if lang=="cpp" and mode=="test":raise RuntimeError("Cold Zig C++ linking remains unverified within caps; use a trusted system g++ for linked tests.")
            frontend=["/opt/zig/zig","cc" if lang=="c" else "c++"]
        elif (SYSTEM/binary).is_file():frontend=["/usr/bin/"+binary]
        else:raise RuntimeError("System compiler unavailable; explicit trusted Zig release can supply a C/C++ frontend.")
        command=frontend+["-std="+st,"-Wall","-Wextra","-Wpedantic","-O1",SOURCES[lang]]
        command+=["-c","-o","program.o"] if mode=="compile" else ["-o","program"]
    return command,["/work/program"]


def run(spec,*,rust_toolchain=None,zig_toolchain=None,compile_seconds=MAX_TIMEOUT):
    spec=validate(spec)
    if type(compile_seconds) is not int or not MAX_TIMEOUT<=compile_seconds<=MAX_COMPILE_TIMEOUT:raise ValueError("Invalid explicit compilation time cap.")
    if rust_toolchain is not None and spec["language"]!="rust":raise ValueError("Rust toolchain only for Rust.")
    if zig_toolchain is not None and not (spec["language"] in ("c","cpp") or (spec["language"]=="rust" and spec["mode"]=="test")):
        raise ValueError("Zig only for C/C++ or Rust linked tests.")
    check_dependencies()
    rust=trusted_rust_toolchain(rust_toolchain)
    zig=trusted_zig_toolchain(zig_toolchain)
    compile_cmd,run_cmd=commands(spec,rust,zig)
    with tempfile.TemporaryDirectory(prefix="glimmer-portable-qa-") as name:
        work=pathlib.Path(name)
        # Explicit source only; never inspect a project or a user's files.
        source=spec["source"].encode("utf-8")
        (work/SOURCES[spec["language"]]).write_bytes(source)
        if zig and spec["language"]=="rust" and spec["mode"]=="test":
            shim=work/"zig-linker"
            shim.write_text(ZIG_LINKER,encoding="utf-8")
            shim.chmod(0o700)
        pre=run_isolated(work,["/usr/bin/python3","-I","-B","-c",PREFLIGHT,
                               os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],
                         timeout=5,rust=rust,zig=zig,label="sandbox_preflight")
        if pre["returncode"]!=0 or pre["timeout"] or pre["output_incomplete"] or pre["output"].strip()!="GLIMMER_SANDBOX_OK":
            return {"status":"sandbox_unavailable","steps":[pre],"source_sha256":hashlib.sha256(source).hexdigest()}
        compile=run_isolated(work,compile_cmd,timeout=compile_seconds,writable=True,rust=rust,zig=zig,label="compile")
        result={"status":"compile_error_or_infrastructure_failure","source_sha256":hashlib.sha256(source).hexdigest(),"steps":[pre,compile],"cases":[]}
        if compile["returncode"]!=0 or compile["timeout"] or compile["output_incomplete"]:return result
        def source_intact():
            try:
                with secure_files.directory_fd(work) as fd:
                    return secure_files.read_at(fd,SOURCES[spec["language"]],MAX_SOURCE)==source
            except (OSError,ValueError):
                return False
        result["source_unchanged"]=source_intact()
        if not result["source_unchanged"]:
            result["status"]="source_changed";return result
        if spec["mode"]=="compile":
            result["status"]="compile_pass";return result
        for i,case in enumerate(spec["cases"],1):
            step=run_isolated(work,run_cmd,stdin=case["stdin"],timeout=spec["timeout"],rust=rust,label="case_"+str(i))
            passed=step["returncode"]==0 and not step["timeout"] and not step["output_incomplete"] and step["output"]==case["expected_stdout"]
            result["steps"].append(step);result["cases"].append({"case":i,"passed":passed})
        result["source_unchanged"]=source_intact()
        result["status"]=("tests_pass" if all(x["passed"] for x in result["cases"]) else "test_failure_or_infrastructure_failure") if result["source_unchanged"] else "source_changed"
        return result
