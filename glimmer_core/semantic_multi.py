"""Hybrid retrieval across explicit private, pinned session indexes; no model submission."""
import argparse,math,sys,json
from . import semantic_index as idx,semantic_memory as s,memory_search as lex,model_profiles
from .session_store import Store,session_id

MAX_SCOPE=8
def scope_of(scope):
    if not isinstance(scope,list) or not 1<=len(scope)<=MAX_SCOPE:raise ValueError("Choose one to eight distinct reviewed indexes.")
    result=[]
    for item in scope:
        if not isinstance(item,dict) or set(item)!={"session","index","index_sha256"}:raise ValueError("Explicit index scope required.")
        sid=session_id(item["session"]);idx.path_of(item["index"])
        result.append(dict(item,session=sid))
    if len({x["session"] for x in result})!=len(result) or len({x["index"] for x in result})!=len(result):raise ValueError("Duplicate session or index.")
    return sorted(result,key=lambda x:x["session"])

def observe(store,scope):
    data=[]
    for item in scope:
        sid=item["session"];index=idx.read_index(item["index"],item["index_sha256"])
        if index["session"]!=sid:raise ValueError("Index/session mismatch.")
        start,end=index["range"];role=index["role"]
        rows,span,revision,store_id,total=idx.snapshot(store,sid,start,end,role)
        if store_id!=index["store_identity"] or len(rows)!=len(index["rows"]) or any(idx.metadata(a)!={k:v for k,v in b.items() if k!="vector"} for a,b in zip(rows,index["rows"])):
            raise ValueError("Indexed canonical sources changed; rebuild explicitly.")
        data.append({"scope":item,"index":index,"rows":rows,"range":span,"revision":revision,"store_identity":store_id,"total":total})
    if len({tuple(x["store_identity"]) for x in data})!=1:raise ValueError("Store changed.")
    return data

def search(store,query,*,scope,python_root,packages,model,tokenizer,confirm_local_embedding=False,mode="hybrid",exact=False,limit=5,min_score=.78,max_bytes=12000,embed=idx.query_vector):
    if confirm_local_embedding is not True:raise ValueError("Explicit local query embedding required.")
    query=s.query_ok(query);scope=scope_of(scope)
    if mode not in ("hybrid","semantic") or type(exact) is not bool or (mode=="semantic" and exact) or type(limit) is not int or not 1<=limit<=10 or type(min_score) not in (int,float) or not math.isfinite(min_score) or not 0<=min_score<=1 or type(max_bytes) is not int or not 1024<=max_bytes<=32000:
        raise ValueError("Invalid rank or byte bounds.")
    matcher=lex.query_matcher(query,exact) if mode=="hybrid" else None
    opts=(python_root,packages,model,tokenizer);emb=s.trusted_paths(*opts)
    snapshots=observe(store,scope)
    if observe(store,scope)!=snapshots:raise ValueError("Reviewed sources changed before query.")
    q=s.vec(idx.encode(embed(query,emb)))
    semantic={};lexical={};all_scores={};chunks=0
    for snap in snapshots:
        chunks+=len(snap["rows"])
        for row,stored in zip(snap["rows"],snap["index"]["rows"]):
            ref=row["ref"];score=sum(a*b for a,b in zip(q,s.vec(stored["vector"])))
            all_scores[ref]=max(all_scores.get(ref,-1),score)
            if score>=min_score and (ref not in semantic or score>semantic[ref][0]):
                semantic[ref]=(score,row)
            if matcher:
                normalized,positions=lex.fold(row["excerpt"]);span=matcher(normalized)
                if span:
                    distance=positions[span[1]-1]-positions[span[0]]+1
                    order=(distance,row["excerpt_start"],row["ref"])
                    if ref not in lexical or order<lexical[ref][0]:lexical[ref]=(order,row)
    sr=sorted(semantic,key=lambda x:(-semantic[x][0],x));lr=sorted(lexical,key=lambda x:lexical[x][0])
    ranks={};selection={};paths={}
    for seq,weight,kind,values in ((sr,1.0,"semantic",semantic),(lr,1.05,"lexical",lexical)):
        for rank,ref in enumerate(seq,1):
            ranks[ref]=ranks.get(ref,0)+weight/(8+rank)
            selection[ref]=values[ref][1]  # lexical excerpt preferred when both match
            paths.setdefault(ref,[]).append(kind)
    if observe(store,scope)!=snapshots or s.trusted_paths(*opts)!=emb:raise ValueError("Source, index or runtime changed during query.")
    hits=[]
    for ref in sorted(ranks,key=lambda x:(-ranks[x],x)):
        row=dict(selection[ref],semantic_score=round(all_scores[ref],6),retrieval=paths[ref],rank_score=round(ranks[ref],8))
        if len(hits)>=limit or len(idx.canonical(hits+[row]))>max_bytes:break
        hits.append(row)
    states=[{"session":x["scope"]["session"],"index_sha256":x["scope"]["index_sha256"],"range":x["range"],
             "revision_sha256":x["revision"],"current_message_count":x["total"],"complete_session_scan":x["range"]==[0,x["total"]],
             "session_changed_since_build":x["revision"]!=x["index"]["built_revision_sha256"]} for x in snapshots]
    return {"scope":states,"chunks_considered":chunks,"matching_messages":len(ranks),"hits":hits,"omitted_by_limits":len(ranks)-len(hits),
            "mode":mode,"query_embedding_count":1,"semantic_model_sha256":s.MODEL_SHA,"semantic_scores_are_evidence":False,"semantic_score_scope":"best indexed chunk of message",
            "full_history_sent":False,"derived_vectors_private":True,"evidence_bytes":len(idx.canonical(hits))}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("store","python-root","packages","model","tokenizer"):p.add_argument("--"+k,required=True)
    p.add_argument("--confirm-local-embedding",required=True,action="store_true")
    p.add_argument("--mode",choices=("semantic","hybrid"),default="hybrid");p.add_argument("--exact",action="store_true")
    p.add_argument("--limit",type=int,default=5);p.add_argument("--min-score",type=float,default=.78);p.add_argument("--max-bytes",type=int,default=12000)
    a=p.parse_args()
    try:
        raw=sys.stdin.buffer.read(65537)
        if len(raw)>65536:raise ValueError("Request too large.")
        request=model_profiles.parse_arguments(raw.decode())
        if set(request)!={"query","scope"}:raise ValueError("Explicit query and scope required.")
        result=search(Store(a.store),request["query"],scope=request["scope"],python_root=a.python_root,packages=a.packages,model=a.model,tokenizer=a.tokenizer,confirm_local_embedding=a.confirm_local_embedding,mode=a.mode,exact=a.exact,limit=a.limit,min_score=a.min_score,max_bytes=a.max_bytes)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,UnicodeError,OverflowError,RecursionError):
        print("Multi-session retrieval refused or incomplete; no source claim.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
