"""Fixed no-dependency Flix check and separately authored assertion QA."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
from . import adopted_skills, code_qa as q, model_profiles, proof_qa, runtime_bundle, secure_files

VERSION="0.82.3"
MANIFEST='[package]\nversion = "0.1.0"\nflix = "0.82.3"\n'
BANNER="Found 'flix.toml'. Checking dependencies...\nResolving Flix dependencies...\nDownloading Flix dependencies...\nResolving Maven dependencies...\nDownloading external jar dependencies...\nDependency resolution completed."
SGR=re.compile(r"\x1b\[[0-9;]*m")
FORBIDDEN=re.compile(r"\b(?:import|unsafe)\b")

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={"source","mode","cases"}:raise ValueError("Explicit source, mode and cases required.")
    source=q.safe_text(spec["source"],32000);mode=spec["mode"];cases=spec["cases"]
    if not source.strip() or "@" in source or FORBIDDEN.search(source):
        raise ValueError("Standalone source without annotations or external imports.")
    if mode not in ("check","test") or not isinstance(cases,list) or len(cases)>16 or (mode=="check" and cases) or (mode=="test" and not cases):
        raise ValueError("Check requires no cases; test requires one to sixteen separately authored cases.")
    for case in cases:
        if not isinstance(case,dict) or set(case)!={"expected","actual"}:raise ValueError("Expected and actual expressions required.")
        for expr in case.values():
            if not q.safe_text(expr,1000).strip() or any(ch in expr for ch in "\r\n@;") or "//" in expr or "/*" in expr or FORBIDDEN.search(expr):
                raise ValueError("One expression per field; no extra definitions or imports.")
    if len({json.dumps(x,sort_keys=True) for x in cases})!=len(cases):raise ValueError("Duplicate cases.")
    return spec

def bundle(root,expected):
    if not isinstance(root,str) or not isinstance(expected,str) or not re.fullmatch(r"[a-f0-9]{64}",expected):
        raise ValueError("Explicit dedicated runtime and SHA required.")
    p=pathlib.Path(root)
    if not p.is_absolute() or p.as_posix()!=root or root.startswith("//") or ".." in p.parts or len(p.parts)<3 or p==pathlib.Path.home():
        raise ValueError("Dedicated runtime required.")
    with secure_files.directory_fd(p):pass
    java=p/"jdk/bin/java";jar=p/"flix.jar"
    if java.is_symlink() or not java.is_file() or not os.access(java,os.X_OK) or jar.is_symlink() or not jar.is_file():
        raise ValueError("JDK and Flix jar required.")
    return p,runtime_bundle.verified(p,expected)

def test_source(cases):
    return "".join("@Test\ndef glimmerTest"+str(i).zfill(2)+"(): Unit \\ Assert = Assert.assertEq(expected = ("+x["expected"]+"), ("+x["actual"]+"))\n" for i,x in enumerate(cases,1))

def classify(step,mode,count):
    if not proof_qa.clean(step):return "failed_or_unconfirmed"
    out=SGR.sub("",step["output"]).replace("\r","\n").strip()
    if "\x1b" in out:return "failed_or_unconfirmed"
    if mode=="check":return "check_pass" if out==BANNER else "failed_or_unconfirmed"
    lines=out.splitlines()
    if not out.startswith(BANNER+"\n") or count<1 or lines.count("Running "+str(count)+" tests...")!=1:
        return "failed_or_unconfirmed"
    summaries=re.findall(r"(?m)^Passed: ([0-9]+), Failed: ([0-9]+)\. Skipped: ([0-9]+)\. Elapsed: [0-9.]+(?:ms|us|s)\.$",out)
    if summaries!=[(str(count),"0","0")]:return "failed_or_unconfirmed"
    names=re.findall(r"(?m)^\s*PASS[ \t]+(glimmerTest[0-9]{2})[ \t]+[0-9.]+(?:ms|us|s)$",out)
    if sorted(names)!=["glimmerTest"+str(i).zfill(2) for i in range(1,count+1)]:
        return "failed_or_unconfirmed"
    if re.search(r"(?m)^\s*(?:FAIL|SKIP)\b",out):return "failed_or_unconfirmed"
    return "tests_pass"

def run(spec,*,root,expected_sha,confirm=False):
    if confirm is not True:raise ValueError("Explicit execution approval required.")
    spec=validate(spec);p,before=bundle(root,expected_sha);q.check_dependencies()
    raw=spec["source"].encode("utf-8");tests=test_source(spec["cases"]).encode("utf-8")
    result={"status":"sandbox_unavailable","source_sha256":hashlib.sha256(raw).hexdigest(),"cases_sha256":hashlib.sha256(tests).hexdigest(),"runtime_tree_sha256":expected_sha,"expected_count":len(spec["cases"]),"steps":[]}
    with tempfile.TemporaryDirectory(prefix="glimmer-flix-") as directory:
        w=pathlib.Path(directory);(w/"src").mkdir();(w/"test").mkdir()
        (w/"src/Main.flix").write_bytes(raw);(w/"test/TestMain.flix").write_bytes(tests);(w/"flix.toml").write_text(MANIFEST)
        def phase(argv,label,timeout,write=False):
            step=q.run_isolated(w,argv,label=label,timeout=timeout,adopted_bundle=p,writable=write)
            result["steps"].append(step);return step
        pre=phase(["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],"sandbox_preflight",5)
        if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        base=["/opt/adopted-bundle/jdk/bin/java","-Xmx512m","-XX:ActiveProcessorCount=2","-Djava.io.tmpdir=/tmp","-jar","/opt/adopted-bundle/flix.jar"]
        version=phase(base+["--version"],"flix_version",5)
        if not proof_qa.clean(version) or version["output"].strip()!="The Flix Programming Language "+VERSION:return result
        step=phase(base+[spec["mode"],"--no-install","--threads","2"],"flix_"+spec["mode"],20,write=True)
        result["status"]=classify(step,spec["mode"],len(spec["cases"]))
        # Re-read with descriptor guards: source, test source and fixed manifest cannot be changed.
        for rel,data in (("src/Main.flix",raw),("test/TestMain.flix",tests),("flix.toml",MANIFEST.encode())):
            if secure_files.read(w/rel,64000)!=data:raise ValueError("Project fixture changed.")
        if bundle(root,expected_sha)!=(p,before):raise ValueError("Runtime changed.")
        return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime",required=True)
    parser.add_argument("--runtime-tree-sha256",required=True)
    parser.add_argument("--confirm-execution",required=True,action="store_true")
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(100001)
        if len(raw)>100000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode("utf-8")),root=args.runtime,expected_sha=args.runtime_tree_sha256,confirm=args.confirm_execution)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"] in ("check_pass","tests_pass") else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Flix QA refused or unavailable; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
