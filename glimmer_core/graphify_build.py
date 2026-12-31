"""Generate an optional Graphify graph from explicitly selected source snapshots."""
import argparse
import hashlib
import json
import os
import pathlib
import sys
import tempfile
from . import code_qa,graphify_query as gq,project_capabilities as caps,project_map,project_propose,router,secure_files,model_profiles
from .cli import bounded_input

EXT={".py",".rs",".c",".h",".cpp",".hpp",".cs",".go",".js",".ts",".tsx",".jsx",".java",".kt",".swift",".zig"}
MAX_BYTES=project_map.MAX_BYTES

def paths_of(request):
    paths=project_map.validate(request)
    if any(pathlib.PurePosixPath(p).suffix.lower() not in EXT for p in paths):
        raise ValueError("Select code files only; no documents, configuration or generated graphs.")
    if any("graphify-out" in pathlib.PurePosixPath(p).parts for p in paths):
        raise ValueError("Do not provide generated graph files.")
    return paths

def read_batch(registry,grant,paths,*,max_bytes=MAX_BYTES,expected_grant_sha=None):
    caps.ident(grant)
    if type(max_bytes) is not int or not 1<=max_bytes<=MAX_BYTES:raise ValueError("Invalid snapshot budget.")
    rows=[];budget=[max_bytes]
    with registry.base.lock() as parent:
        g=project_propose.grant_at(registry,parent,grant)
        digest=hashlib.sha256(caps.canonical(g)).hexdigest()
        if expected_grant_sha is not None and digest!=expected_grant_sha:raise ValueError("Grant changed before reading.")
        with caps.bound_scope(g) as scope:
            for path in paths:
                text,sha,size=caps.read_text(scope,path,budget=budget)
                raw=text.encode("utf-8")
                if hashlib.sha256(raw).hexdigest()!=sha:raise ValueError("Source normalization refused.")
                rows.append({"path":path,"sha256":sha,"bytes":size,"text":text})
    return digest,rows

def refs(rows):
    return [{k:r[k] for k in ("path","sha256","bytes")} for r in rows]

def inspect_graph(text,rows):
    nodes,edges=gq.graph_schema(text)
    graph=gq.exact_json(text)
    paths={r["path"] for r in rows}
    # Every reported local source must belong to the selected snapshot. Unknown
    # external references remain incomplete rather than quietly imported.
    seen=set()
    for node in graph["nodes"]:
        source=node.get("source_file")
        if not isinstance(source,str) or source not in paths:
            raise ValueError("Graph refers to an unselected source.")
        seen.add(source)
    for edge in graph.get("links",graph.get("edges",[])):
        source=edge.get("source_file")
        if not isinstance(source,str) or source not in paths:
            raise ValueError("Graph edge refers to an unselected source.")
    if seen!=paths:raise ValueError("One or more selected files not represented; incomplete graph.")
    if router.contains_secret(text):raise ValueError("Potentially sensitive graph.")
    return nodes,edges

def build(registry,grant,request,*,python_root,packages,confirm_trusted_runtime=False,runner=code_qa.run_isolated):
    if confirm_trusted_runtime is not True:raise ValueError("Explicit trusted runtime approval required.")
    paths=paths_of(request)
    grant_sha,rows=read_batch(registry,grant,paths)
    runtime,python=gq.trusted_runtime(python_root,packages)
    code_qa.check_dependencies()
    with tempfile.TemporaryDirectory(prefix="glimmer-graphify-build-") as directory:
        work=pathlib.Path(directory);project=work/"project";project.mkdir(mode=0o700)
        for row in rows:
            dest=project/row["path"];dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            dest.write_bytes(row["text"].encode("utf-8"));dest.chmod(0o600)
        pre=runner(work,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,
                        os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],
                   timeout=5,graphify=runtime,label="graphify-build-preflight")
        if pre["returncode"]!=0 or pre["timeout"] or pre["output_incomplete"] or pre["output"].strip()!="GLIMMER_SANDBOX_OK":
            raise ValueError("Graphify sandbox preflight failed.")
        # Fixed code-only update, using Graphify's own standard node-link graph
        # construction (no raw-format conversion or independent graph engine).
        phase=runner(work,[python,"-I","-B","-c",gq.BOOTSTRAP,"update","/work/project"],
                     timeout=20,writable=True,graphify=runtime,label="graphify-build")
        if phase["returncode"]!=0 or phase["timeout"] or phase["output_incomplete"] or "no LLM needed" not in phase.get("output",""):
            raise ValueError("Incomplete Graphify extraction.")
        for row in rows:
            dest=project/row["path"]
            with secure_files.directory_fd(dest.parent) as fd:
                after=secure_files.read_at(fd,dest.name,caps.MAX_FILE)
            if hashlib.sha256(after).hexdigest()!=row["sha256"]:raise ValueError("Sandbox changed source copy.")
        with secure_files.directory_fd(project/"graphify-out") as fd:
            raw=secure_files.read_at(fd,"graph.json",caps.MAX_FILE)
        text=raw.decode("utf-8","strict")
        nodes,edges=inspect_graph(text,rows)
    current,again=read_batch(registry,grant,paths)
    if current!=grant_sha or refs(rows)!=refs(again):raise ValueError("Source or grant changed during extraction.")
    return {"status":"observed_graph_artifact","graphify_version":gq.VERSION,"grant_id":grant,"grant_sha256":grant_sha,
            "sources":refs(rows),"graph_sha256":hashlib.sha256(raw).hexdigest(),"graph_text":text,"graph_nodes":nodes,"graph_edges":edges,
            "sandbox_preflight":True,"network_enabled":False,"runtime_relationships_verified":False,"semantic_extraction_verified":False,
            "production_actions_executed":False,"phase":{"seconds":phase["seconds"],"returncode":phase["returncode"]}}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry",required=True)
    parser.add_argument("--grant",required=True)
    parser.add_argument("--python-root",required=True)
    parser.add_argument("--packages",required=True)
    parser.add_argument("--confirm-trusted-runtime",action="store_true",required=True)
    args=parser.parse_args()
    try:
        request=model_profiles.parse_arguments(bounded_input(12000))
        result=build(caps.Registry(args.registry),args.grant,request,python_root=args.python_root,packages=args.packages,
                     confirm_trusted_runtime=args.confirm_trusted_runtime)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,RecursionError,KeyError):
        print("Graphify build refused or incomplete; no production graph written.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
