"""Explicit, read-only project capabilities. No model dispatch or shell."""
import contextlib
import hashlib
import json
import os
import pathlib
import re
import stat

from . import secure_files
from .session_store import Store
from .model_profiles import parse_arguments, validate_arguments
from .router import contains_secret

FILE="capabilities.json"
LIMIT=128*1024
MAX_GRANTS=32
MAX_FILE=250_000
MAX_FILES=256
MAX_ENTRIES=1024
MAX_BYTES=8*1024*1024
MAX_DEPTH=12
OPS={"project_list","project_read","project_search"}
ID=re.compile(r"[a-z][a-z0-9-]{1,39}\Z")
# Adapted from the original capability name guard; deliberately conservative.
SENSITIVE=re.compile(r"(?:secret|credential|password|api[-_]?key|private[-_]?key|keyring|cookie|id_rsa|id_ed25519|^access[-_]?token|^refresh[-_]?token|^tokens?\.(?:json|txt|ya?ml|ini|cfg)$|\.pem$|\.key$)",re.I)
EXCLUDED={"target","node_modules","vendor","__pycache__","build","dist","cache","backups","logs","credentials","secrets"}
EXT={".txt",".md",".rst",".py",".rs",".c",".h",".cpp",".hpp",".cs",".go",".js",".ts",".tsx",".jsx",".html",".css",".json",".toml",".yaml",".yml",".ini",".cfg",".xml",".csv",".sql",".sh",".lua"}
EXACT={"Makefile","Cargo.toml","README","LICENSE"}
FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW


def canonical(obj):
    raw=json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
    if len(raw)>LIMIT:raise ValueError("Manifest exceeds limit.")
    return raw


def exact(obj,keys):
    if not isinstance(obj,dict) or set(obj)!=set(keys.split()):raise ValueError("Invalid manifest/argument fields.")


def ident(value):
    if not isinstance(value,str) or not ID.fullmatch(value):raise ValueError("Invalid grant ID.")
    return value


def safe_name(name):
    return isinstance(name,str) and bool(name) and name not in (".","..") and not name.startswith(".") and name.isprintable() and "/" not in name and "\\" not in name and name.lower() not in EXCLUDED and not SENSITIVE.search(name) and not contains_secret(name)


def rel(value, *, scope=False):
    if scope and value==".":return ()
    if not isinstance(value,str) or not 1<=len(value)<=300:raise ValueError("Invalid relative path.")
    parts=value.split("/")
    if len(parts)>MAX_DEPTH or not all(safe_name(x) for x in parts):
        raise ValueError("Path outside approved scope or sensitive.")
    return tuple(parts)


def source_extension(name):
    return pathlib.PurePosixPath(name).suffix.lower() in EXT or name in EXACT


def root_path(value):
    if not isinstance(value,str) or not 1<=len(value)<=500:
        raise ValueError("Explicit project root required.")
    p=pathlib.Path(value)
    # No system trees or entire home/root mounts; only a dedicated selected folder.
    if not p.is_absolute() or str(p)!=value or p==pathlib.Path.home() or len(p.parts)<3 or any(not safe_name(x) for x in p.parts[1:]):
        raise ValueError("Choose a dedicated absolute project folder.")
    if p.parts[1] in {"etc","proc","sys","dev","usr","var","boot","root","opt","bin","sbin","lib","lib64"}:
        raise ValueError("System tree is not a project.")
    return p


def inode(st):
    return [st.st_dev,st.st_ino]


def check_inode(value):
    if not isinstance(value,list) or len(value)!=2 or any(type(x) is not int or x<0 for x in value):
        raise ValueError("Invalid directory identity.")


def validate_grant(g):
    exact(g,"id root scope root_inode scope_inode operations")
    ident(g["id"]);root_path(g["root"]);rel(g["scope"],scope=True)
    check_inode(g["root_inode"]);check_inode(g["scope_inode"])
    ops=g["operations"]
    if not isinstance(ops,list) or not ops or any(not isinstance(x,str) or x not in OPS for x in ops) or len(set(ops))!=len(ops):
        raise ValueError("Unknown or duplicate operation.")
    return g


def validate_manifest(m):
    exact(m,"format grants")
    if type(m["format"]) is not int or m["format"]!=1 or not isinstance(m["grants"],list) or len(m["grants"])>MAX_GRANTS:
        raise ValueError("Invalid capability manifest.")
    ids=set()
    for g in m["grants"]:
        validate_grant(g)
        if g["id"] in ids:raise ValueError("Duplicate grant ID.")
        ids.add(g["id"])
    return m


@contextlib.contextmanager
def relative_dir(parent,parts):
    fd=os.dup(parent)
    try:
        for part in parts:
            child=os.open(part,FLAGS,dir_fd=fd)
            os.close(fd);fd=child
        yield fd
    finally:
        os.close(fd)


@contextlib.contextmanager
def bound_scope(g):
    validate_grant(g)
    with secure_files.directory_fd(root_path(g["root"])) as root:
        if inode(os.fstat(root))!=g["root_inode"]:raise ValueError("Project root changed; regrant explicitly.")
        with relative_dir(root,rel(g["scope"],scope=True)) as scope:
            if inode(os.fstat(scope))!=g["scope_inode"]:raise ValueError("Scope changed; regrant explicitly.")
            yield scope


def grant_record(gid,root,scope,operations):
    p=root_path(root)
    with secure_files.directory_fd(p) as fd:
        with relative_dir(fd,rel(scope,scope=True)) as sd:
            g={"id":ident(gid),"root":str(p),"scope":scope,
               "root_inode":inode(os.fstat(fd)),"scope_inode":inode(os.fstat(sd)),
               "operations":sorted(operations)}
            return validate_grant(g)


# Original read-only tool schema and exact-field validation conventions.
def schemas(grant):
    validate_grant(grant)
    table={
      "project_list":("List readable candidate source paths, not contents.",{},[]),
      "project_read":("Read text in explicitly granted scope.",{"path":{"type":"string"},"start":{"type":"integer"},"length":{"type":"integer"}},["path"]),
      "project_search":("Literal case-insensitive search in approved text files.",{"query":{"type":"string"},"limit":{"type":"integer"}},["query"])
    }
    out=[]
    for op in grant["operations"]:
        label,props,required=table[op]
        out.append({"type":"function","function":{"name":op,"description":label,"strict":True,
          "parameters":{"type":"object","properties":props,"required":required,"additionalProperties":False}}})
    return out


def bounds(value,low,high):
    if type(value) is not int or not low<=value<=high:raise ValueError("Invalid numeric argument.")
    return value


def read_text(scope,path,*,budget=None):
    parts=rel(path)
    if not source_extension(parts[-1]):raise ValueError("Only permitted source/text types.")
    with relative_dir(scope,parts[:-1]) as parent:
        raw,st=secure_files.read_at(parent,parts[-1],MAX_FILE if budget is None else min(MAX_FILE,budget[0]),with_stat=True)
        if budget is not None:budget[0]-=len(raw)
        if st.st_nlink!=1:raise ValueError("Hardlinked file refused.")
    # Scan entire bounded file before disclosing even a page.
    if b"\0" in raw:raise ValueError("Binary file refused.")
    text=raw.decode("utf-8-sig","strict")
    if contains_secret(text) or any(ord(c)<32 and c not in "\n\r\t" for c in text):
        raise ValueError("Sensitive or unsupported text refused.")
    return text,hashlib.sha256(raw).hexdigest(),len(raw)


def scan(scope):
    """Bounded traversal with descriptors; no symlinks, hidden dirs or hardlinks."""
    entries=0;files=[];skipped=0
    def walk(fd,prefix):
        nonlocal entries,skipped
        with os.scandir(fd) as iterator:
            names=[]
            for entry in iterator:
                entries+=1
                if entries>MAX_ENTRIES:raise ValueError("Scope entry limit exceeded; grant narrower folder.")
                names.append(entry.name)
        for name in sorted(names):
            if not safe_name(name):
                skipped+=1;continue
            try:st=os.stat(name,dir_fd=fd,follow_symlinks=False)
            except OSError:
                skipped+=1;continue
            parts=prefix+(name,)
            if len(parts)>MAX_DEPTH or len("/".join(parts))>300:
                skipped+=1;continue
            if stat.S_ISDIR(st.st_mode):
                try:
                    child=os.open(name,FLAGS,dir_fd=fd)
                except OSError:
                    skipped+=1;continue
                try:
                    if inode(os.fstat(child))!=inode(st):
                        skipped+=1;continue
                    walk(child,parts)
                finally:os.close(child)
            elif stat.S_ISREG(st.st_mode) and st.st_nlink==1 and source_extension(name) and st.st_size<=MAX_FILE:
                files.append("/".join(parts))
                if len(files)>MAX_FILES:raise ValueError("Scope file limit exceeded; grant narrower folder.")
            else:skipped+=1
    walk(scope,())
    return files,skipped


def execute(g,operation,args):
    spec=next((x["function"] for x in schemas(g) if x["function"]["name"]==operation),None)
    if spec is None:raise ValueError("Operation not explicitly granted.")
    validate_arguments(args,spec["parameters"])
    with bound_scope(g) as scope:
        if operation=="project_list":
            paths,skipped=scan(scope)
            result={"paths":paths,"skipped_entries":skipped,"note":"Candidate paths only; content not verified."}
        elif operation=="project_read":
            path=args["path"];start=bounds(args.get("start",0),0,MAX_FILE)
            length=bounds(args.get("length",1600),1,4000)
            text,digest,_=read_text(scope,path)
            if start>len(text):raise ValueError("Offset out of range.")
            end=min(start+length,len(text))
            result={"path":path,"sha256":digest,"text":text[start:end],"start":start,"next":end if end<len(text) else None}
        elif operation=="project_search":
            query=args["query"];limit=bounds(args.get("limit",20),1,50)
            if not isinstance(query,str) or not 1<=len(query.strip())<=150 or contains_secret(query) or any(ord(c)<32 for c in query):
                raise ValueError("Invalid or potentially sensitive query.")
            pattern=re.compile(re.escape(query),re.I)
            paths,skipped=scan(scope);hits=[];count=unreadable=0;budget=[MAX_BYTES]
            for path in paths:
                if budget[0]<=0:raise ValueError("Scope byte limit exceeded; grant narrower folder.")
                try:text,digest,size=read_text(scope,path,budget=budget)
                except (ValueError,OSError,UnicodeError):
                    unreadable+=1;continue
                for number,line in enumerate(text.splitlines(),1):
                    for match in pattern.finditer(line):
                        count+=1
                        if len(hits)>=limit:continue
                        left=max(0,match.start()-80);right=min(len(line),left+400)
                        hits.append({"path":path,"sha256":digest,"line":number,"column":match.start()+1,
                                     "excerpt":line[left:right],"excerpt_start":left+1,
                                     "match_complete":match.end()<=right})
            result={"hits":hits,"matches_in_readable_files":count,"limited":count>len(hits),
                    "skipped_entries":skipped,"unreadable_files":unreadable,
                    "all_candidates_read":not unreadable,"bytes_read":MAX_BYTES-budget[0],
                    "note":"Literal matches only; excluded entries and unreadable content are not searched."}
        else:raise ValueError("Unsupported operation.")
    # Hash actual returned observation; no claim of external authentication.
    packet={"grant":g["id"],"operation":operation,"result":result}
    wire=json.dumps(packet,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
    return dict(packet,receipt_sha256=hashlib.sha256(wire).hexdigest())


class Registry:
    def __init__(self,path):
        self.base=Store(path)
    def initialize(self):
        self.base.initialize()
        with self.base.lock():
            secure_files.write_new(self.base.path/FILE,canonical({"format":1,"grants":[]}))
    def read_at(self,parent):
        raw,st=secure_files.read_at(parent,FILE,LIMIT,private=True,with_stat=True)
        if st.st_nlink!=1:raise ValueError("Hardlinked manifest refused.")
        return validate_manifest(parse_arguments(raw.decode("utf-8"))),raw
    def status(self):
        with self.base.lock() as parent:return self.read_at(parent)[0]
    def grant(self,gid,root,scope,operations):
        g=grant_record(gid,root,scope,operations)
        with self.base.lock() as parent:
            m,old=self.read_at(parent)
            if len(m["grants"])>=MAX_GRANTS or any(x["id"]==gid for x in m["grants"]):raise ValueError("Grant ID exists or registry full; revoke explicitly first.")
            m["grants"].append(g)
            secure_files.replace(self.base.path/FILE,old,canonical(validate_manifest(m)))
        return g
    def revoke(self,gid):
        ident(gid)
        with self.base.lock() as parent:
            m,old=self.read_at(parent)
            rows=[g for g in m["grants"] if g["id"]!=gid]
            if len(rows)==len(m["grants"]):raise ValueError("Grant not found.")
            m["grants"]=rows
            secure_files.replace(self.base.path/FILE,old,canonical(validate_manifest(m)))
    def invoke(self,gid,operation,args,*,expected_grant=None):
        ident(gid)
        # Keep the registry lock across the read so revoke cannot race dispatch.
        with self.base.lock() as parent:
            m,_=self.read_at(parent)
            g=next((x for x in m["grants"] if x["id"]==gid),None)
            if g is None:raise ValueError("Explicit grant required.")
            if expected_grant is not None and g!=expected_grant:raise ValueError("Grant changed; authorize again explicitly.")
            return execute(g,operation,args)
    def schemas(self,gid):
        ident(gid)
        with self.base.lock() as parent:
            m,_=self.read_at(parent)
            g=next((x for x in m["grants"] if x["id"]==gid),None)
            if g is None:raise ValueError("Explicit grant required.")
            return schemas(g)
