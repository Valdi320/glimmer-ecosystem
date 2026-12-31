"""Small explicit project source map: hashes and Python AST facts, no code execution."""
import argparse
import ast
import hashlib
import json
import pathlib
import re
import sys
from . import project_capabilities as caps, model_profiles

MAX_FILES=16
MAX_BYTES=256000
MAX_AST=4000
MAX_FACTS=400

def validate(data):
    if not isinstance(data,dict) or set(data)!={"paths"} or not isinstance(data["paths"],list) or not 1<=len(data["paths"])<=MAX_FILES:
        raise ValueError("Explicit source paths required.")
    paths=data["paths"]
    seen=set()
    for path in paths:
        parts=caps.rel(path)
        if tuple(parts) in seen or not caps.source_extension(parts[-1]):raise ValueError("Duplicate or unsupported file.")
        seen.add(tuple(parts))
    return sorted(paths)

def python_facts(text):
    try:tree=ast.parse(text)
    except (SyntaxError,ValueError,RecursionError):return "syntax_unconfirmed",[]
    nodes=list(ast.walk(tree))
    if len(nodes)>MAX_AST:return "ast_limit",[]
    facts=[]
    def add(kind,node,name,**extra):
        if len(facts)>=MAX_FACTS:raise OverflowError("Too many facts.")
        facts.append({"kind":kind,"line":node.lineno,"column_utf8":node.col_offset,"name":name,**extra})
    def declarations(body,owner=""):
        for node in body:
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                name=owner+node.name
                add("class_declaration" if isinstance(node,ast.ClassDef) else "async_function_declaration" if isinstance(node,ast.AsyncFunctionDef) else "function_declaration",node,name)
                if isinstance(node,ast.ClassDef):declarations(node.body,name+".")
    try:
        # Only direct module/class declarations. Imports at any syntactic
        # location are facts about source text, never assertions of execution.
        declarations(tree.body)
        for node in nodes:
            if isinstance(node,ast.Import):
                for n in node.names:add("import_literal",node,n.name,alias=n.asname)
            elif isinstance(node,ast.ImportFrom):
                for n in node.names:add("from_import_literal",node,"."*node.level+(node.module or ""),imported=n.name,alias=n.asname)
    except (OverflowError,RecursionError):return "fact_limit",[]
    return "python_ast_facts",sorted(facts,key=lambda x:(x["line"],x["column_utf8"],x["kind"],x["name"],x.get("imported","")))

def add_local_candidates(rows):
    paths={r["path"] for r in rows if r["path"].endswith(".py")}
    for row in rows:
        for fact in row["facts"]:
            if fact["kind"] not in ("import_literal","from_import_literal"):continue
            module=fact["name"]
            count=len(module)-len(module.lstrip("."))
            rest=module.lstrip(".")
            parts=rest.split(".") if rest else []
            if count:
                package=pathlib.PurePosixPath(row["path"]).parts[:-1]
                if count>len(package):package=None
                else:package=package[:len(package)-count+1]
                if package is None:parts=[]
                else:parts=[*package,*parts]
            if parts:
                prefix="/".join(parts)
                possibles=[prefix+".py",prefix+"/__init__.py"]
            else:possibles=[]
            fact["possible_local_targets"]=sorted(set(possibles)&paths)
            fact["resolution"]="syntactic_candidate_only" if fact["possible_local_targets"] else "not_resolved"

def snapshot(registry,grant,data):
    paths=validate(data);caps.ident(grant)
    rows=[];budget=[MAX_BYTES]
    # Atomic permission check against revocation by cooperating applications;
    # all path operations still use existing bound read-only scope and FD checks.
    with registry.base.lock() as parent:
        manifest,_=registry.read_at(parent)
        g=next((x for x in manifest["grants"] if x["id"]==grant),None)
        if g is None or "project_read" not in g["operations"]:raise ValueError("Explicit project_read grant required.")
        grant_sha=hashlib.sha256(caps.canonical(g)).hexdigest()
        with caps.bound_scope(g) as scope:
            for path in paths:
                if budget[0]<=0:raise ValueError("Source map input limit exceeded.")
                text,digest,size=caps.read_text(scope,path,budget=budget)
                status,facts=python_facts(text) if pathlib.PurePosixPath(path).suffix==".py" else ("digest_only",[])
                rows.append({"path":path,"sha256":digest,"bytes":size,"analysis":status,"facts":facts})
            # Read again under the same grant and refuse a detected change rather
            # than describing a mixture known to have changed during the scan.
            budget=[MAX_BYTES]
            for row in rows:
                _,digest,size=caps.read_text(scope,row["path"],budget=budget)
                if digest!=row["sha256"] or size!=row["bytes"]:raise ValueError("Source changed during scan; retry explicitly.")
    add_local_candidates(rows)
    # Only hashes and observed syntactic facts. No absolute root, code bodies,
    # inferred call graph, confirmed runtime import resolution, or mutable index on disk.
    binding={"version":1,"grant_id":grant,"grant_sha256":grant_sha,"files":[{"path":r["path"],"sha256":r["sha256"],"bytes":r["bytes"]} for r in rows]}
    return {"status":"observed_snapshot","grant_id":grant,"grant_sha256":grant_sha,"files":rows,
            "snapshot_sha256":hashlib.sha256(caps.canonical(binding)).hexdigest(),
            "runtime_relationships_verified":False,"atomic_filesystem_snapshot":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry",required=True)
    parser.add_argument("--grant",required=True)
    parser.add_argument("--expect-snapshot")
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(20001)
        if len(raw)>20000:raise ValueError("Input too large.")
        if args.expect_snapshot is not None and not re.fullmatch(r"[a-f0-9]{64}",args.expect_snapshot):raise ValueError("Invalid snapshot hash.")
        result=snapshot(caps.Registry(args.registry),args.grant,model_profiles.parse_arguments(raw.decode("utf-8")))
        if args.expect_snapshot is not None:
            result={"status":"current" if result["snapshot_sha256"]==args.expect_snapshot else "stale",
                    "snapshot_sha256":result["snapshot_sha256"],"runtime_relationships_verified":False}
        print(json.dumps(result,ensure_ascii=True));return 3 if result["status"]=="stale" else 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,OverflowError,RecursionError):
        print("Source map refused; inspect explicit permissions, inputs and limits.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
