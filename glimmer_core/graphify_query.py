"""Optional bounded Graphify CLI query against an explicitly granted graph copy."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
from . import code_qa, project_capabilities as caps, router, secure_files, model_profiles
from .cli import bounded_input

VERSION="0.9.58"
GRAPH_PATH="/work/graphify-out/graph.json"
MAX_NODES=2000
MAX_EDGES=5000
BOOTSTRAP=("import sys; sys.path.insert(0,'/opt/graphify-packages'); "
           "from importlib.metadata import version; "
           "assert version('graphifyy')=='0.9.58'; "
           "from graphify.__main__ import main; sys.argv=['graphify',*sys.argv[1:]]; main()")

def exact_json(text):
    def pairs(items):
        d={}
        for k,v in items:
            if k in d:raise ValueError("Duplicate JSON key.")
            d[k]=v
        return d
    def reject(_):raise ValueError("Nonfinite JSON.")
    return json.loads(text,object_pairs_hook=pairs,parse_constant=reject)

def graph_schema(text):
    data=exact_json(text)
    if not isinstance(data,dict) or not isinstance(data.get("nodes"),list) or not 1<=len(data["nodes"])<=MAX_NODES:
        raise ValueError("Invalid graph nodes.")
    if type(data.get("directed")) is not bool or type(data.get("multigraph")) is not bool:
        raise ValueError("Invalid graph flags.")
    if ("links" in data)==("edges" in data):raise ValueError("Exactly one edge collection required.")
    edges=data.get("links",data.get("edges"))
    if not isinstance(edges,list) or len(edges)>MAX_EDGES:raise ValueError("Invalid graph edges.")
    nodes=set()
    for n in data["nodes"]:
        if not isinstance(n,dict) or not isinstance(n.get("id"),str) or not 1<=len(n["id"])<=300 or n["id"] in nodes:
            raise ValueError("Invalid or duplicate node ID.")
        nodes.add(n["id"])
    for e in edges:
        if not isinstance(e,dict) or not isinstance(e.get("source"),str) or not isinstance(e.get("target"),str) or e["source"] not in nodes or e["target"] not in nodes:
            raise ValueError("Dangling or malformed graph edge.")
        if "_src" in e or "_tgt" in e:
            if not isinstance(e.get("_src"),str) or not isinstance(e.get("_tgt"),str) or {e["_src"],e["_tgt"]}!={e["source"],e["target"]}:
                raise ValueError("Invalid stored edge direction markers.")
    return len(nodes),len(edges)

def resolve_exact(text,request):
    # The upstream CLI uses fuzzy scoring, even for an unknown node; explicit
    # graph operations must not silently return a plausible route for the wrong ID.
    if request["operation"]=="query":
        return request["arguments"]
    nodes=exact_json(text)["nodes"]
    resolved=[]
    for arg in request["arguments"]:
        matches={n["id"] for n in nodes if n["id"]==arg or n.get("label")==arg}
        if len(matches)!=1:raise ValueError("Unknown or ambiguous exact node label/ID.")
        value=next(iter(matches))
        if value.lstrip().startswith("-") or router.contains_secret(value) or any(ord(c)<32 for c in value):
            raise ValueError("Unsafe node ID.")
        resolved.append(value)
    return resolved

def output_identity(text,operation,resolved,output):
    # The upstream path resolver is still fuzzy after the explicit input check.
    # Check the displayed endpoint identity without pretending to verify the
    # stored graph's relationship to the actual source code.
    if operation=="query":return None
    if operation=="explain":
        ids=re.findall(r"^  ID:\s*(.+)$",output,re.M)
        return ids==resolved
    nodes=exact_json(text)["nodes"]
    labels={n["id"]:n.get("label") or n["id"] for n in nodes}
    selected=[labels[nid] for nid in resolved]
    if any(not isinstance(label,str) or not label.isprintable() or list(labels.values()).count(label)!=1 for label in selected):
        return False
    if operation=="affected":
        return output.splitlines()[:1]==["Affected nodes for "+selected[0]]
    lines=output.splitlines()
    if len(lines)!=2 or not re.fullmatch(r"Shortest path \(\d+ hops?\):",lines[0]):
        return False
    route=lines[1].strip()
    return route.startswith(selected[0]+" ") and route.endswith(" "+selected[1])

def trusted_runtime(python_root,packages):
    root=pathlib.Path(python_root)
    packages=pathlib.Path(packages)
    m=re.fullmatch(r"cpython-(3\.[0-9]+)\.[0-9]+-linux-[a-z0-9_]+-gnu",root.name)
    if not m or packages.name!="site-packages" or packages.parent.name!="python"+m[1] or packages.parent.parent.name!="lib":
        raise ValueError("Select explicit compatible UV CPython root and Graphify site-packages.")
    exe=root/"bin"/("python"+m[1])
    with secure_files.directory_fd(root),secure_files.directory_fd(root/"bin"),secure_files.directory_fd(root/"lib"),secure_files.directory_fd(packages):
        if exe.is_symlink() or not exe.is_file() or not os.access(exe,os.X_OK):
            raise ValueError("Trusted real Python binary required.")
        with secure_files.directory_fd(packages/("graphifyy-"+VERSION+".dist-info")) as fd:
            metadata=secure_files.read_at(fd,"METADATA",128*1024).decode("utf-8")
        if "Name: graphifyy" not in metadata.splitlines() or "Version: "+VERSION not in metadata.splitlines():
            raise ValueError("Unsupported Graphify version.")
        with secure_files.directory_fd(packages/"graphify"):pass
    return (root,packages),"/opt/graphify-python/bin/python"+m[1]

def validate(request):
    caps.exact(request,"graph operation arguments")
    path=request["graph"];caps.rel(path)
    if pathlib.PurePosixPath(path).suffix!=".json":raise ValueError("Select a JSON graph.")
    op=request["operation"];args=request["arguments"]
    if op not in ("query","path","explain","affected") or not isinstance(args,list) or len(args)!=(2 if op=="path" else 1):
        raise ValueError("Unsupported operation or argument count.")
    for arg in args:
        if not isinstance(arg,str) or not 1<=len(arg.strip())<=500 or arg.lstrip().startswith("-") or router.contains_secret(arg) or any(ord(c)<32 for c in arg):
            raise ValueError("Invalid graph query argument.")
    flags=["--budget","1200"] if op=="query" else ["--depth","2"] if op=="affected" else []
    return path,[op,*args,*flags,"--graph",GRAPH_PATH]

def read_graph(registry,grant,path,*,expected_grant_sha=None):
    caps.ident(grant)
    with registry.base.lock() as parent:
        manifest,_=registry.read_at(parent)
        g=next((x for x in manifest["grants"] if x["id"]==grant),None)
        if g is None or "project_read" not in g["operations"]:raise ValueError("Explicit project_read grant required.")
        gsha=hashlib.sha256(caps.canonical(g)).hexdigest()
        if expected_grant_sha is not None and gsha!=expected_grant_sha:raise ValueError("Grant changed before reading.")
        with caps.bound_scope(g) as scope:
            text,digest,size=caps.read_text(scope,path)
    return gsha,text,digest,size

def query(registry,grant,request,*,python_root,packages,confirm_trusted_runtime=False,runner=code_qa.run_isolated,expected_grant_sha=None):
    if confirm_trusted_runtime is not True:raise ValueError("Explicit trusted runtime approval required.")
    path,argv=validate(request)
    gsha,text,digest,size=read_graph(registry,grant,path,expected_grant_sha=expected_grant_sha)
    nodes,edges=graph_schema(text)
    resolved=resolve_exact(text,request)
    argv[1:1+len(resolved)]=resolved
    runtime,python=trusted_runtime(python_root,packages)
    code_qa.check_dependencies()
    with tempfile.TemporaryDirectory(prefix="glimmer-graphify-") as directory:
        work=pathlib.Path(directory)
        copy=work/"graphify-out";copy.mkdir(mode=0o700)
        graph=copy/"graph.json";original=text.encode("utf-8")
        graph.write_bytes(original);graph.chmod(0o600)
        # Only the disposable lab is writable. The chosen package and Python roots
        # are mounted read-only. No HOME, network or GPU is passed to the process.
        pre=runner(work,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,
                         os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],
                   timeout=5,graphify=runtime,label="graphify-preflight")
        if pre["returncode"]!=0 or pre["timeout"] or pre["output_incomplete"] or pre["output"].strip()!="GLIMMER_SANDBOX_OK":
            raise ValueError("Graphify sandbox preflight failed.")
        result=runner(work,[python,"-I","-B","-c",BOOTSTRAP,*argv],timeout=10,writable=True,graphify=runtime,label="graphify-query")
        with secure_files.directory_fd(copy) as fd:
            after=secure_files.read_at(fd,"graph.json",caps.MAX_FILE)
        if after!=original:raise ValueError("Sandbox Graphify changed its input copy.")
    current,_text,after,size_after=read_graph(registry,grant,path,expected_grant_sha=gsha)
    if (current,after,size_after)!=(gsha,digest,size):raise ValueError("Grant or graph changed during query.")
    out=result.get("output")
    if not isinstance(out,str) or router.contains_secret(out):raise ValueError("Potentially sensitive output.")
    ambiguous=bool(re.search(r"warning:.*match was ambiguous",out,re.I))
    identity=output_identity(text,request["operation"],resolved,out)
    complete=(result.get("returncode")==0 and result.get("timeout") is False and result.get("output_incomplete") is False and not ambiguous and identity is not False)
    return {"status":"graphify_output" if complete else "incomplete_graphify_output","graph_sha256":digest,"graph_nodes":nodes,"graph_edges":edges,
            "graphify_version":VERSION,"sandbox_preflight":True,"exact_node_ids":None if request["operation"]=="query" else resolved,"upstream_ambiguity_warning":ambiguous,"displayed_endpoint_identity_checked":identity,"operation":request["operation"],"result":result,"untrusted_output":True,
            "runtime_relationships_verified":False,"graph_current_against_source_verified":False,"production_actions_executed":False},0 if complete else 3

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
        result,rc=query(caps.Registry(args.registry),args.grant,request,python_root=args.python_root,packages=args.packages,
                        confirm_trusted_runtime=args.confirm_trusted_runtime)
        print(json.dumps(result,ensure_ascii=True));return rc
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,RecursionError,KeyError):
        print("Graphify query refused; inspect explicit grant, input and trusted runtime.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
