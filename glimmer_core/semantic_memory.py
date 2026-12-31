"""Ephemeral CPU-only E5 retrieval from an explicitly selected canonical session."""
import argparse,base64,hashlib,json,math,os,pathlib,re,struct,sys,tempfile
from . import code_qa,secure_files,router,model_profiles,memory_search,proof_qa
from .session_store import Store,session_id
from .memory_view import history_view

MODEL_SHA="f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193"
TOKENIZER_SHA="0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"
DIM=384
MAX_CHUNKS=128
BATCH=10
MAX_MESSAGES=96

def trusted_paths(python_root,packages,model,tokenizer):
    values=[python_root,packages,model,tokenizer]
    if any(not isinstance(x,str) or not 1<=len(x)<=4096 for x in values):raise ValueError("Explicit local paths required.")
    p,k,m,t=map(pathlib.Path,values)
    if any(not x.is_absolute() or ".." in x.parts for x in (p,k,m,t)):raise ValueError("Explicit absolute paths required.")
    if not re.fullmatch(r"cpython-3\.13\.\d+-linux-[a-z0-9_-]+",p.name) or k.name!="site-packages" or m.name not in ("model.onnx","model_quantized.onnx") or t.name!="tokenizer.json":raise ValueError("Select exact known E5 runtime artifacts.")
    for x in (p,k,m.parent,t.parent):
        with secure_files.directory_fd(x):pass
    if not (p/"bin/python3.13").is_file() or not all((k/x).is_dir() for x in ("numpy","onnxruntime","tokenizers")):raise ValueError("Incomplete trusted runtime.")
    if m.is_symlink() or t.is_symlink() or proof_qa.file_hash(m)!=MODEL_SHA or proof_qa.file_hash(t)!=TOKENIZER_SHA:raise ValueError("Embedding model/tokenizer fingerprint mismatch.")
    return p,k,m,t

def vec(value):
    if not isinstance(value,str):raise ValueError("Invalid vector encoding.")
    raw=base64.b64decode(value,validate=True)
    if len(raw)!=DIM*4:raise ValueError("Wrong embedding dimensions.")
    v=struct.unpack("<384f",raw)
    if not all(math.isfinite(x) for x in v) or not .995<=sum(x*x for x in v)<=1.005:raise ValueError("Invalid normalized vector.")
    return v

def normalize(raw,count):
    d=model_profiles.parse_arguments(raw)
    if not isinstance(d,dict) or set(d)!={"vectors","dims","provider","elapsed_s"} or d["dims"]!=DIM or d["provider"]!="CPUExecutionProvider" or not isinstance(d["vectors"],list) or len(d["vectors"])!=count:raise ValueError("Invalid CPU embedding response.")
    if type(d["elapsed_s"]) not in (int,float) or not math.isfinite(d["elapsed_s"]) or d["elapsed_s"]<0:raise ValueError("Invalid inference duration.")
    return [vec(v) for v in d["vectors"]]

def query_ok(query):
    if not isinstance(query,str) or not query.strip() or len(query)>240 or router.contains_secret(query) or re.search(r"(?i)\b(?:contrase(?:ñ|n)a|password|token de acceso|credenciales|clave privada|private key|api.?key)\b",query):raise ValueError("Invalid or potentially sensitive query.")
    return query.strip()

def chunks(record,start,end,role):
    visible=history_view(record["messages"]);n=len(visible)
    if type(start) is not int or start<0 or (end is not None and type(end) is not int):raise ValueError("Invalid message range.")
    end=n if end is None else end
    if not start<end<=n or end-start>MAX_MESSAGES:raise ValueError("Choose an explicit range of at most 96 messages.")
    if role not in (None,"user","assistant"):raise ValueError("Invalid role.")
    rows=[]
    for i in range(start,end):
        msg=visible[i];text=msg["content"]
        if text is None or (role is not None and msg["role"]!=role):continue
        sha=memory_search.digest(text)
        for offset in range(0,len(text),240):
            part=text[offset:offset+320]
            if not part.strip():continue
            if len(rows)>=MAX_CHUNKS:raise ValueError("Chunk budget exceeded; choose a smaller range.")
            rows.append({"ref":f"{record['id']}:{i}","sha256":sha,"role":msg["role"],"excerpt":part,"excerpt_start":offset})
    return rows,(start,end)

def inference(query,rows,emb,runner=code_qa.run_isolated):
    code_qa.check_dependencies()
    worker=pathlib.Path(__file__).with_name("e5_worker.py").read_bytes()
    if len(worker)>16384:raise ValueError("Worker source exceeded bound.")
    scores=[]
    with tempfile.TemporaryDirectory(prefix="glimmer-e5-") as directory:
        w=pathlib.Path(directory);p=w/"worker.py";p.write_bytes(worker);p.chmod(0o600)
        pre=runner(w,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],timeout=5,embedding=emb,label="embedding-preflight")
        if pre["returncode"] or pre["timeout"] or pre["output_incomplete"] or pre["output"].strip()!="GLIMMER_SANDBOX_OK":raise ValueError("Embedding sandbox unavailable.")
        first=None
        for start in range(0,len(rows),BATCH):
            group=rows[start:start+BATCH]
            r=runner(w,["/opt/e5-python/bin/python3.13","-I","-B","/work/worker.py"],stdin=json.dumps({"queries":[query],"passages":[x["excerpt"] for x in group]},ensure_ascii=False),timeout=15,embedding=emb,label="embedding-batch")
            if r["returncode"] or r["timeout"] or r["output_incomplete"]:raise ValueError("Embedding inference unavailable.")
            v=normalize(r["output"],len(group)+1);q=v[0]
            if first is None:first=q
            elif sum(a*b for a,b in zip(first,q))<.999:raise ValueError("Inconsistent query vector.")
            scores.extend(sum(a*b for a,b in zip(q,other)) for other in v[1:])
        with secure_files.directory_fd(w) as fd:
            if secure_files.read_at(fd,"worker.py",16384)!=worker:raise ValueError("Embedding worker changed.")
    return scores

def search(store,query,*,session,python_root,packages,model,tokenizer,confirm_local_embedding=False,start=0,end=None,role=None,limit=5,min_score=.78,embed=inference):
    if confirm_local_embedding is not True:raise ValueError("Explicit local embedding disclosure required.")
    query=query_ok(query);sid=session_id(session)
    if type(limit) is not int or not 1<=limit<=10 or type(min_score) not in (int,float) or not math.isfinite(min_score) or not 0<=min_score<=1:raise ValueError("Invalid relevance limits.")
    opts=(python_root,packages,model,tokenizer);emb=trusted_paths(*opts)
    with store.lock() as parent:
        rec,raw=store.read_at(parent,sid);rows,span=chunks(rec,start,end,role);snapshot=hashlib.sha256(raw).hexdigest()
    if rows:
        scores=embed(query,rows,emb)
    else:scores=[]
    if len(scores)!=len(rows) or any(type(s) not in (int,float) or not math.isfinite(s) or abs(s)>1.01 for s in scores):raise ValueError("Invalid similarity scores.")
    hits=[];seen=set();matching=len({rows[i]["ref"] for i,x in enumerate(scores) if x>=min_score})
    for i,s in sorted(enumerate(scores),key=lambda x:(-x[1],x[0])):
        row=rows[i]
        if s<min_score or row["ref"] in seen:continue
        seen.add(row["ref"]);hits.append(dict(row,semantic_score=round(s,6)))
        if len(hits)>=limit:break
    with store.lock() as parent:
        _,current=store.read_at(parent,sid)
        if hashlib.sha256(current).hexdigest()!=snapshot:raise ValueError("Session changed during retrieval; retry.")
    if trusted_paths(*opts)!=emb:raise ValueError("Embedding runtime changed.")
    # Similarity is a retrieval signal, not truth. Canonical source remains the authority.
    return {"session":sid,"range":list(span),"chunks_considered":len(rows),"matching_messages":matching,"session_revision_sha256":snapshot,"hits":hits,"model":"multilingual-e5-small-int8","model_sha256":MODEL_SHA,"tokenizer_sha256":TOKENIZER_SHA,"provider":"CPUExecutionProvider" if rows else None,"embedding_performed":bool(rows),"derived_index_persisted":False,"semantic_scores_are_evidence":False,"complete_session_scan":span== (0,len(rec["messages"]))}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ("store","session","python-root","packages","model","tokenizer"):parser.add_argument("--"+k,required=True)
    parser.add_argument("--start",type=int,default=0);parser.add_argument("--end",type=int);parser.add_argument("--role",choices=("user","assistant"));parser.add_argument("--limit",type=int,default=5);parser.add_argument("--min-score",type=float,default=.78);parser.add_argument("--confirm-local-embedding",action="store_true",required=True)
    a=parser.parse_args()
    try:
        query=sys.stdin.buffer.read(2049).decode("utf-8")
        r=search(Store(a.store),query,session=a.session,python_root=a.python_root,packages=a.packages,model=a.model,tokenizer=a.tokenizer,confirm_local_embedding=a.confirm_local_embedding,start=a.start,end=a.end,role=a.role,limit=a.limit,min_score=a.min_score)
        print(json.dumps(r,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print("Semantic retrieval refused or incomplete; no memory claim.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
