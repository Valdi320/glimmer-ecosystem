"""Fixed, dependency-free Gleam-to-JavaScript check with exact stdout."""
import argparse,hashlib,json,os,pathlib,re,sys,tempfile
from . import adopted_skills,code_qa as q,model_profiles,proof_qa,script_qa,secure_files

PACKAGE="glimmer_smoke"
TEMPLATE='name = "glimmer_smoke"\nversion = "1.0.0"\ntarget = "javascript"\n'
HARNESS='import * as p from "./glimmer_smoke.mjs"; console.log("GLEAM_RESULT", p.main());\n'
MAX_MODULES=64
MAX_MODULE_BYTES=4*1024*1024

def fingerprint(path,expected):
    if not isinstance(expected,str) or not re.fullmatch(r"[0-9a-f]{64}",expected) or proof_qa.file_hash(path)!=expected:
        raise ValueError("Pinned compiler/runtime fingerprint mismatch.")

def copy_modules(root,dest):
    # No symlinks, packages, arbitrary files or source tree in run phase.
    root=pathlib.Path(root)
    with secure_files.directory_fd(root):pass
    rows=[];total=0
    for p in sorted(root.iterdir()):
        if p.name=="_gleam_artefacts" and not p.is_symlink() and p.is_dir():continue
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.mjs",p.name):
            # Gleam can emit declarations and package metadata; do not execute or copy them.
            if p.is_symlink() or not p.is_file():raise ValueError("Unexpected generated entry.")
            continue
        with secure_files.directory_fd(root) as fd:
            raw,st=secure_files.read_at(fd,p.name,MAX_MODULE_BYTES,with_stat=True)
        if st.st_nlink!=1 or not raw:raise ValueError("Invalid generated module.")
        total+=len(raw);rows.append((p.name,raw))
        if total>MAX_MODULE_BYTES or len(rows)>MAX_MODULES:raise ValueError("Generated module limit.")
    if PACKAGE+".mjs" not in {n for n,_ in rows} or "glimmer-harness.mjs" in {n for n,_ in rows}:
        raise ValueError("Expected fixed module or harness collision.")
    for name,raw in rows:(dest/name).write_bytes(raw)
    return {name:hashlib.sha256(raw).hexdigest() for name,raw in rows}

def run(spec,*,compiler,compiler_sha,node,node_sha,runner=q.run_isolated):
    if not isinstance(spec,dict) or set(spec)!={"source","expected_stdout"}:raise ValueError("Explicit source and expected output required.")
    source=q.safe_text(spec["source"]).encode();expected=q.safe_text(spec["expected_stdout"],q.MAX_OUTPUT)
    if not source.strip():raise ValueError("Empty source.")
    compiler=adopted_skills.trusted_binary(compiler)
    if compiler.name!="gleam":raise ValueError("Explicit Gleam compiler required.")
    node=script_qa.trusted_node(node)
    fingerprint(compiler,compiler_sha);fingerprint(node,node_sha)
    q.check_dependencies()
    result={"status":"sandbox_unavailable","source_sha256":hashlib.sha256(source).hexdigest(),"steps":[]}
    def phase(work,args,label,**kw):
        s=runner(work,args,label=label,**kw);result["steps"].append(s);return s
    def preflight(work,label,**kw):
        s=phase(work,["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],label,timeout=5,**kw)
        return proof_qa.clean(s) and s["output"].strip()=="GLIMMER_SANDBOX_OK"
    with tempfile.TemporaryDirectory(prefix="glimmer-gleam-build-") as build,tempfile.TemporaryDirectory(prefix="glimmer-gleam-run-") as execution:
        w=pathlib.Path(build);r=pathlib.Path(execution)
        (w/"src").mkdir();(w/"src"/(PACKAGE+".gleam")).write_bytes(source);(w/"gleam.toml").write_text(TEMPLATE)
        if not preflight(w,"gleam-compile-preflight",adopted=compiler):return result
        result["status"]="compile_failure"
        s=phase(w,["/opt/adopted-binary","build","--target","javascript"],"gleam-compile",timeout=15,writable=True,adopted=compiler)
        if not proof_qa.clean(s):return result
        def unchanged():
            for rel,raw in (("gleam.toml",TEMPLATE.encode()),("src/"+PACKAGE+".gleam",source)):
                p=w/rel
                with secure_files.directory_fd(p.parent) as fd:
                    if secure_files.read_at(fd,p.name,q.MAX_SOURCE)!=raw:raise ValueError("Build input changed.")
        unchanged()
        modules=copy_modules(w/"build"/"dev"/"javascript"/PACKAGE,r)
        (r/"glimmer-harness.mjs").write_text(HARNESS)
        result["modules"]=modules
        if not preflight(r,"gleam-run-preflight",node=node):return result
        s=phase(r,["/opt/node","--no-addons","/work/glimmer-harness.mjs"],"gleam-run",timeout=5,node=node)
        for name,sha in modules.items():
            with secure_files.directory_fd(r) as fd:
                if hashlib.sha256(secure_files.read_at(fd,name,MAX_MODULE_BYTES)).hexdigest()!=sha:raise ValueError("Generated module changed.")
        unchanged();fingerprint(compiler,compiler_sha);fingerprint(node,node_sha)
        result["status"]="tests_pass" if proof_qa.clean(s) and s["output"]==expected else "test_failure"
        return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("compiler","compiler-sha","node","node-sha"):p.add_argument("--"+arg,required=True)
    a=p.parse_args()
    try:
        raw=sys.stdin.buffer.read(1000001)
        if len(raw)>1000000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode()),compiler=a.compiler,compiler_sha=a.compiler_sha,node=a.node,node_sha=a.node_sha)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"]=="tests_pass" else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Gleam QA refused or unavailable; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
