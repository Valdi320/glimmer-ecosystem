"""Private, explicitly scoped, bounded derived vector cache; no transcript text stored."""
import argparse,base64,hashlib,json,math,os,pathlib,re,struct,sys
from . import semantic_memory as s,secure_files,session_transfer,project_capabilities as caps,model_profiles
from .session_store import Store,session_id

MAX_INDEX=300000
def path_of(value):
    if not isinstance(value,str) or not 1<=len(value)<=4096:raise ValueError("Explicit index path required.")
    p=pathlib.Path(value)
    if not p.is_absolute() or str(p)!=value or p.suffix!=".json" or not caps.safe_name(p.name):raise ValueError("Private absolute JSON path required.")
    return p
def private_parent(fd):
    st=os.fstat(fd)
    if st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError("Index directory must be private and user-owned.")
def canonical(v):return json.dumps(v,ensure_ascii=True,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(raw):return hashlib.sha256(raw).hexdigest()
def metadata(row):
    return {k:row[k] for k in ("ref","sha256","role","excerpt_start")}|{"length":len(row["excerpt"])}
def encode(v):
    raw=base64.b64encode(struct.pack("<384f",*v)).decode("ascii");s.vec(raw);return raw
def passages(rows,emb):
    groups=[([],[x["excerpt"] for x in rows[i:i+s.BATCH]]) for i in range(0,len(rows),s.BATCH)]
    return [v for group in s.vector_batches(groups,emb) for v in group]
def query_vector(query,emb):return s.vector_batches([([query],[])],emb)[0][0]

def snapshot(store,sid,start,end,role):
    with store.lock() as parent:
        st=os.fstat(parent);r,raw=store.read_at(parent,sid);rows,span=s.chunks(r,start,end,role)
        return rows,list(span),digest(raw),[st.st_dev,st.st_ino],len(r["messages"])

def build(store,*,session,index,python_root,packages,model,tokenizer,confirm_local_embedding=False,confirm_create=False,start=0,end=None,role=None,embed=passages):
    if confirm_local_embedding is not True or confirm_create is not True:raise ValueError("Explicit local disclosure and private index creation required.")
    sid=session_id(session);p=path_of(index);opts=(python_root,packages,model,tokenizer);emb=s.trusted_paths(*opts)
    with secure_files.directory_fd(p.parent) as fd:
        private_parent(fd);identity=session_transfer.destination_identity(fd);secure_files.patch_require_absent(fd,p.name)
        rows,span,revision,store_id,_=snapshot(store,sid,start,end,role)
        if not rows:raise ValueError("No visible chunks to index.")
        vectors=embed(rows,emb)
        if len(vectors)!=len(rows):raise ValueError("Incomplete vectors.")
        records=[metadata(row)|{"vector":encode(v)} for row,v in zip(rows,vectors)]
        # Never persist raw message or excerpt text in the derived cache.
        data={"format":1,"session":sid,"range":span,"role":role,"store_identity":store_id,"built_revision_sha256":revision,
              "model_sha256":s.MODEL_SHA,"tokenizer_sha256":s.TOKENIZER_SHA,"rows":records}
        raw=canonical(data)
        if len(raw)>MAX_INDEX:raise ValueError("Index exceeds bound.")
        after=snapshot(store,sid,span[0],span[1],role)
        if after[2]!=revision or after[3]!=store_id or s.trusted_paths(*opts)!=emb:raise ValueError("Source or runtime changed during build.")
        def verify():
            with secure_files.directory_fd(p.parent) as cur:
                private_parent(cur)
                if session_transfer.destination_identity(cur)!=identity:raise ValueError("Index parent changed.")
        gid=os.fstat(fd).st_gid if os.fstat(fd).st_mode&0o2000 else os.getegid()
        secure_files.patch_create_at(fd,p.name,raw,gid,MAX_INDEX,verify)
        check,st=secure_files.read_at(fd,p.name,MAX_INDEX,private=True,with_stat=True)
        if check!=raw or st.st_nlink!=1:raise ValueError("Index creation not verified.")
        verify()
    return {"status":"private_index_created","index":str(p),"index_sha256":digest(raw),"session":sid,"range":span,"chunks":len(rows),"bytes":len(raw),"raw_text_persisted":False,"derived_vectors_private":True}

def read_index(index,expected):
    p=path_of(index)
    if not isinstance(expected,str) or not re.fullmatch(r"[a-f0-9]{64}",expected):raise ValueError("Expected index SHA required.")
    with secure_files.directory_fd(p.parent) as fd:
        private_parent(fd);raw,st=secure_files.read_at(fd,p.name,MAX_INDEX,private=True,with_stat=True)
    if st.st_nlink!=1 or digest(raw)!=expected:raise ValueError("Index changed or hardlinked.")
    d=model_profiles.parse_arguments(raw.decode("utf-8"))
    if set(d)!={"format","session","range","role","store_identity","built_revision_sha256","model_sha256","tokenizer_sha256","rows"} or type(d["format"]) is not int or d["format"]!=1 or d["model_sha256"]!=s.MODEL_SHA or d["tokenizer_sha256"]!=s.TOKENIZER_SHA:
        raise ValueError("Unsupported index.")
    if not re.fullmatch(r"[a-f0-9]{64}",str(d["built_revision_sha256"])) or not isinstance(d["range"],list) or len(d["range"])!=2 or not isinstance(d["rows"],list) or not 1<=len(d["rows"])<=s.MAX_CHUNKS:raise ValueError("Invalid index metadata.")
    for row in d["rows"]:
        if not isinstance(row,dict) or set(row)!={"ref","sha256","role","excerpt_start","length","vector"}:raise ValueError("Invalid index record.")
        s.vec(row["vector"])
    return d

def extend(store,*,session,index,expected_index_sha,destination,end,python_root,packages,model,tokenizer,
           confirm_local_embedding=False,confirm_create=False,embed=passages):
    """Reuse complete verified batches; rebuild the old partial tail with new rows."""
    if confirm_local_embedding is not True or confirm_create is not True:
        raise ValueError("Explicit local disclosure and private index creation required.")
    sid=session_id(session);src=path_of(index);dst=path_of(destination)
    if src==dst:raise ValueError("Choose a new index destination.")
    data=read_index(index,expected_index_sha)
    if data["session"]!=sid:raise ValueError("Index scope mismatch.")
    start,old_end=data["range"];role=data["role"]
    if type(start) is not int or type(old_end) is not int or type(end) is not int or not start<old_end<end or end-start>s.MAX_MESSAGES:
        raise ValueError("Choose a larger explicit end within the original range limit.")
    opts=(python_root,packages,model,tokenizer);emb=s.trusted_paths(*opts)
    with secure_files.directory_fd(dst.parent) as fd:
        private_parent(fd);identity=session_transfer.destination_identity(fd);secure_files.patch_require_absent(fd,dst.name)
        with store.lock() as parent:
            st=os.fstat(parent);r,raw=store.read_at(parent,sid);revision=digest(raw);store_id=[st.st_dev,st.st_ino]
            old_rows,_=s.chunks(r,start,old_end,role);rows,span=s.chunks(r,start,end,role)
        count=len(old_rows)
        old_meta=[metadata(x) for x in old_rows]
        if store_id!=data["store_identity"] or count!=len(data["rows"]) or old_meta!=[{k:v for k,v in x.items() if k!="vector"} for x in data["rows"]] or old_meta!=[metadata(x) for x in rows[:count]]:
            raise ValueError("Old indexed canonical sources changed; rebuild explicitly.")
        added=rows[count:]
        # Quantized E5 varies with batch padding. Preserve only complete old
        # batches when extending; recompute the last incomplete batch together
        # with new rows so the layout is identical to a fresh index.
        reused=count-count%s.BATCH if added else count
        changed=rows[reused:]
        vectors=embed(changed,emb) if changed else []
        if len(vectors)!=len(changed):raise ValueError("Incomplete new vectors.")
        records=list(data["rows"][:reused])+[metadata(row)|{"vector":encode(v)} for row,v in zip(changed,vectors)]
        out={**data,"range":list(span),"built_revision_sha256":revision,"rows":records}
        result=canonical(out)
        if len(result)>MAX_INDEX:raise ValueError("Extended index exceeds bound.")
        # Keep the canonical store lock through publication; never mutate the old cache.
        with store.lock() as parent:
            def verify():
                with secure_files.directory_fd(dst.parent) as cur:
                    private_parent(cur)
                    if session_transfer.destination_identity(cur)!=identity:raise ValueError("Index parent changed.")
                st=os.fstat(parent);_,current=store.read_at(parent,sid)
                if [st.st_dev,st.st_ino]!=store_id or digest(current)!=revision or read_index(index,expected_index_sha)!=data or s.trusted_paths(*opts)!=emb:
                    raise ValueError("Source, old index or embedding runtime changed during extension.")
            verify()
            gid=os.fstat(fd).st_gid if os.fstat(fd).st_mode&0o2000 else os.getegid()
            secure_files.patch_create_at(fd,dst.name,result,gid,MAX_INDEX,verify)
            check,st=secure_files.read_at(fd,dst.name,MAX_INDEX,private=True,with_stat=True)
            if check!=result or st.st_nlink!=1:raise ValueError("Index extension not verified.")
            verify()
    return {"status":"private_index_extended","index":str(dst),"index_sha256":digest(result),"session":sid,
            "range":list(span),"chunks":len(rows),"reused_chunks":reused,"newly_embedded_chunks":len(added),"reembedded_tail_chunks":count-reused,"embedded_chunks":len(changed),
            "bytes":len(result),"raw_text_persisted":False,"derived_vectors_private":True,"previous_index_sha256":expected_index_sha}

def search(store,query,*,session,index,expected_index_sha,python_root,packages,model,tokenizer,confirm_local_embedding=False,limit=5,min_score=.78,embed=query_vector):
    if confirm_local_embedding is not True:raise ValueError("Explicit local embedding disclosure required.")
    query=s.query_ok(query);sid=session_id(session)
    if type(limit) is not int or not 1<=limit<=10 or type(min_score) not in (int,float) or not math.isfinite(min_score) or not 0<=min_score<=1:raise ValueError("Invalid rank bounds.")
    data=read_index(index,expected_index_sha)
    if data["session"]!=sid:raise ValueError("Index scope mismatch.")
    opts=(python_root,packages,model,tokenizer);emb=s.trusted_paths(*opts)
    start,end=data["range"];role=data["role"]
    rows,span,revision,store_id,total=snapshot(store,sid,start,end,role)
    if store_id!=data["store_identity"] or len(rows)!=len(data["rows"]) or any(metadata(a)!={k:v for k,v in b.items() if k!="vector"} for a,b in zip(rows,data["rows"])):
        raise ValueError("Indexed canonical sources changed; rebuild explicitly.")
    q=s.vec(encode(embed(query,emb)))
    scores=[sum(a*b for a,b in zip(q,s.vec(x["vector"]))) for x in data["rows"]]
    hits=[];seen=set();matching=len({rows[i]["ref"] for i,x in enumerate(scores) if x>=min_score})
    for i,score in sorted(enumerate(scores),key=lambda x:(-x[1],x[0])):
        row=rows[i]
        if score<min_score or row["ref"] in seen:continue
        seen.add(row["ref"]);hits.append(dict(row,semantic_score=round(score,6)))
        if len(hits)>=limit:break
    after=snapshot(store,sid,start,end,role)
    if after[2]!=revision or after[3]!=store_id or read_index(index,expected_index_sha)!=data or s.trusted_paths(*opts)!=emb:raise ValueError("Index, runtime or session changed during query.")
    return {"session":sid,"range":span,"index_sha256":expected_index_sha,"chunks_considered":len(rows),"matching_messages":matching,"session_revision_sha256":revision,"role":role,"model_sha256":s.MODEL_SHA,"hits":hits,"current_message_count":total,"complete_session_scan":span==[0,total],"session_changed_since_build":revision!=data["built_revision_sha256"],"semantic_scores_are_evidence":False,"derived_vectors_private":True}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("action",choices=("build","search","extend"))
    for k in ("store","session","index","python-root","packages","model","tokenizer"):parser.add_argument("--"+k,required=True)
    parser.add_argument("--start",type=int,default=0);parser.add_argument("--end",type=int);parser.add_argument("--role",choices=("user","assistant"))
    parser.add_argument("--limit",type=int,default=5);parser.add_argument("--min-score",type=float,default=.78)
    parser.add_argument("--destination");parser.add_argument("--expected-index-sha");parser.add_argument("--confirm-create",action="store_true");parser.add_argument("--confirm-local-embedding",action="store_true",required=True)
    a=parser.parse_args();opts={"session":a.session,"index":a.index,"python_root":a.python_root,"packages":a.packages,"model":a.model,"tokenizer":a.tokenizer,"confirm_local_embedding":a.confirm_local_embedding}
    try:
        if a.action=="build":
            if a.expected_index_sha or a.destination or a.limit!=5 or a.min_score!=.78:raise ValueError("Invalid build options.")
            r=build(Store(a.store),confirm_create=a.confirm_create,start=a.start,end=a.end,role=a.role,**opts)
        elif a.action=="extend":
            if a.start!=0 or a.role is not None or a.end is None or not a.destination or a.limit!=5 or a.min_score!=.78:
                raise ValueError("Extension inherits the existing start and role, and requires a new end and destination.")
            r=extend(Store(a.store),expected_index_sha=a.expected_index_sha,destination=a.destination,end=a.end,
                     confirm_create=a.confirm_create,**opts)
        else:
            if a.confirm_create or a.destination or a.start!=0 or a.end is not None or a.role is not None:raise ValueError("Index query uses its fixed scope.")
            r=search(Store(a.store),sys.stdin.buffer.read(2049).decode("utf-8"),expected_index_sha=a.expected_index_sha,limit=a.limit,min_score=a.min_score,**opts)
        print(json.dumps(r,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError,struct.error):
        print("Index refused or incomplete; no source claim.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
