"""Read-only, offline, selected-text comparison of Git HEAD, index and working file."""
import argparse,difflib,hashlib,json,os,pathlib,re,stat,sys,unicodedata
from . import project_git as g,project_capabilities as caps,secure_files,router

MAX_TEXT=24000
MAX_DIFF=48000
OID=re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})\Z")
MODE={"100644","100755"}
# Only fixed Git commands; raw object reads never use textconv/smudge.
BASE=g.GIT_BASE[:1]+["GIT_NO_REPLACE_OBJECTS=1","GIT_NO_LAZY_FETCH=1","GIT_LITERAL_PATHSPECS=1"]+g.GIT_BASE[1:]
CONFIG=BASE+["config","--no-includes","--name-only","--get-regexp",r"^(filter\.|include\.|includeif\.|remote\..*\.promisor$|extensions\.partialclone$)"]

def selected_path(path):
    parts=caps.rel(path)
    if not caps.source_extension(parts[-1]):raise ValueError("Selected text/source file required.")
    return parts

def valid_oid(raw):
    if not isinstance(raw,str) or not OID.fullmatch(raw):raise ValueError("Invalid Git object ID.")
    return raw

def command(args,label):
    r=g.q.run_isolated(pathlib.Path("."),BASE+args,timeout=5,label=label)
    if not g.proof_qa.clean(r):raise ValueError("Git observation failed or exceeded bound.")
    return r["output"]

def parse_entry(raw,path,kind):
    if raw=="":return None
    if not raw.endswith("\0") or raw.count("\0")!=1:raise ValueError("Expected one exact file entry.")
    meta,sep,name=raw[:-1].partition("\t")
    if sep!="\t" or name!=path:raise ValueError("Git path mismatch.")
    fields=meta.split(" ")
    if len(fields)!=3:raise ValueError("Unexpected Git entry.")
    if kind=="head":mode,typ,oid=fields
    elif kind=="index":mode,oid,typ=fields
    else:raise ValueError("Invalid entry kind.")
    if mode not in MODE or typ!=("blob" if kind=="head" else "0"):
        raise ValueError("Only ordinary non-conflicted text file entries accepted.")
    return mode,valid_oid(oid)

def checked_text(raw):
    if len(raw)>MAX_TEXT:raise ValueError("Selected text exceeds bound.")
    text=raw.decode("utf-8","strict")
    if router.contains_secret(text) or any(unicodedata.category(c) in ("Cc","Cf","Zl","Zp") and c not in "\r\n\t" for c in text) or "\r" in text.replace("\r\n",""):
        raise ValueError("Sensitive or unsupported text.")
    lines=text.splitlines(keepends=True)
    if len(lines)>2000 or any(len(x)>4096 for x in lines):raise ValueError("Selected text line bound exceeded.")
    return text

def git_blob(entry):
    if entry is None:return None
    mode,oid=entry
    raw=command(["cat-file","blob",oid],"git_blob").encode("utf-8")
    # Verify exact returned bytes independently against the object identifier.
    prefix=b"blob "+str(len(raw)).encode()+b"\0"
    digest=(hashlib.sha1 if len(oid)==40 else hashlib.sha256)(prefix+raw).hexdigest()
    if digest!=oid:raise ValueError("Git object bytes or identifier mismatch.")
    checked_text(raw)
    return mode,raw

def working(fd,parts):
    try:
        with caps.relative_dir(fd,parts[:-1]) as parent:
            raw,st=secure_files.read_at(parent,parts[-1],MAX_TEXT,with_stat=True)
            if st.st_nlink!=1:raise ValueError("Hardlinked working file refused.")
            checked_text(raw)
            return ("100755" if st.st_mode&stat.S_IXUSR else "100644",raw)
    except FileNotFoundError:return None

def no_alternates(fd):
    # Object stores and refs in linked/alternate repositories are outside scope.
    with caps.relative_dir(fd,(".git",)) as dot:
        for name in ("commondir","gitdir"):
            try:os.stat(name,dir_fd=dot,follow_symlinks=False)
            except FileNotFoundError:continue
            raise ValueError("Linked Git repository refused.")
        for parts in (("objects","info"),):
            try:
                with caps.relative_dir(dot,parts) as parent:
                    for name in ("alternates","http-alternates"):
                        try:os.stat(name,dir_fd=parent,follow_symlinks=False)
                        except FileNotFoundError:continue
                        raise ValueError("Alternate object store refused.")
            except FileNotFoundError:pass

def snapshot(fd,path,parts):
    head=valid_oid(command(["rev-parse","--verify","HEAD^{commit}"],"git_head").removesuffix("\n"))
    tree=parse_entry(command(["ls-tree","-z",head,"--",path],"git_head_entry"),path,"head")
    index=parse_entry(command(["ls-files","--stage","-z","--",path],"git_index_entry"),path,"index")
    return head,git_blob(tree),git_blob(index),working(fd,parts)

def describe(entry):
    if entry is None:return {"exists":False,"mode":None,"bytes":0,"sha256":None}
    mode,raw=entry
    return {"exists":True,"mode":mode,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}

def compare(before,after,old_label,new_label,path):
    old=checked_text(before[1]) if before is not None else ""
    new=checked_text(after[1]) if after is not None else ""
    # Keep individual lines as JSON strings; do not corrupt an absent final LF.
    lines=list(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),
                fromfile=old_label+"/"+path,tofile=new_label+"/"+path,lineterm="\n"))
    if sum(len(x.encode("utf-8")) for x in lines)>MAX_DIFF:raise ValueError("Selected diff exceeds bound.")
    return {"different":before!=after,"before":describe(before),"after":describe(after),"diff_lines":lines}

def inspect(root,path,*,confirm=False):
    if confirm is not True:raise ValueError("Explicit local text inspection required.")
    p=caps.root_path(root);parts=selected_path(path)
    g.q.check_dependencies()
    if not (g.q.SYSTEM/"git").is_file():raise ValueError("System Git unavailable.")
    with g.selected(p) as (fd,before):
        no_alternates(fd)
        pre=g.q.run_isolated(pathlib.Path("."),["/usr/bin/python3","-I","-B","-c",g.PREFLIGHT,
               os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],label="sandbox_preflight")
        if not g.proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":raise ValueError("Read-only offline sandbox unavailable.")
        conf=g.q.run_isolated(pathlib.Path("."),CONFIG,timeout=5,label="git_filter_config")
        if conf["returncode"]!=1 or conf["timeout"] or conf["output_incomplete"] or conf["output"]!="":
            raise ValueError("Configured filters/includes/promisor or unconfirmed Git config refused.")
        first=snapshot(fd,path,parts)
        head,base,index,work=first
        if base is None and index is None and work is None:raise ValueError("Selected file absent in all three views.")
        staged=compare(base,index,"HEAD","index",path)
        unstaged=compare(index,work,"index","worktree",path)
        if sum(len(x.encode("utf-8")) for k in (staged,unstaged) for x in k["diff_lines"])>MAX_DIFF:
            raise ValueError("Combined diff exceeds bound.")
        if snapshot(fd,path,parts)!=first or g.metadata(fd)!=before or g.nested_mounts(p):
            raise ValueError("Repository changed during review.")
        no_alternates(fd)
        with secure_files.directory_fd(p) as current:
            if caps.inode(os.fstat(current))!=caps.inode(os.fstat(fd)):raise ValueError("Selected repository changed.")
    return {"status":"observed","path":path,"head_commit":head,"staged":staged,"unstaged":unstaged,
            "read_only":True,"offline":True,"raw_text_comparison":True,"atomic_snapshot":False,"model_disclosure":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",required=True);parser.add_argument("--path",required=True)
    parser.add_argument("--confirm-inspection",action="store_true")
    args=parser.parse_args()
    try:
        print(json.dumps(inspect(args.root,args.path,confirm=args.confirm_inspection),ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,RecursionError):
        print("Read-only Git text review refused or unconfirmed; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
