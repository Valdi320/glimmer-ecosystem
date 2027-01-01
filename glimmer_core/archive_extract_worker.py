"""Fixed offline archive extraction worker; inert output only."""
import json,os,pathlib,re,stat,sys,tarfile,zipfile
MAX_FILES=512
MAX_FILE=8*1024*1024
MAX_TOTAL=32*1024*1024
PART=re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,119}")
HIDDEN={".gitignore",".gitattributes",".github",".cargo"}

def parts(name,directory=False):
    if not isinstance(name,str) or not 1<=len(name)<=400 or name.endswith("//"):
        raise ValueError("Invalid archive path.")
    if directory and name.endswith("/"):name=name[:-1]
    chunks=name.split("/")
    if len(chunks)>8 or any((not PART.fullmatch(x) and x not in HIDDEN) or x in (".git","__pycache__") for x in chunks):
        raise ValueError("Unsafe or unsupported archive path.")
    return chunks

def extract(archive,out,kind):
    out.mkdir(mode=0o700)
    seen=set();count=0;files=0;total=0
    def put(name,size,is_dir,stream=None):
        nonlocal count,files,total
        path=parts(name,is_dir);key=tuple(path);count+=1
        if key in seen or count>MAX_FILES or type(size) is not int or not 0<=size<=MAX_FILE:
            raise ValueError("Duplicate or oversized archive member.")
        if total+size>MAX_TOTAL:raise ValueError("Archive expansion too large.")
        seen.add(key);target=out.joinpath(*path)
        if is_dir:
            if size or (target.exists() and not target.is_dir()):raise ValueError("Directory conflict.")
            target.mkdir(mode=0o700,parents=True,exist_ok=True)
            return
        if target.exists() or stream is None:raise ValueError("File conflict.")
        target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"wb") as file:
            remaining=size
            while remaining:
                chunk=stream.read(min(remaining,256*1024))
                if not chunk:raise ValueError("Truncated archive member.")
                file.write(chunk);remaining-=len(chunk)
            if stream.read(1):raise ValueError("Archive member exceeds declared size.")
        files+=1;total+=size
    if kind=="zip":
        with zipfile.ZipFile(archive) as z:
            infos=z.infolist()
            if len(infos)>MAX_FILES:raise ValueError("Too many archive members.")
            for m in infos:
                mode=m.external_attr>>16;typ=stat.S_IFMT(mode)
                if m.orig_filename!=m.filename or m.flag_bits&1 or m.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) or typ not in (0,stat.S_IFREG,stat.S_IFDIR):
                    raise ValueError("Unsupported ZIP member.")
                if m.is_dir():
                    if typ==stat.S_IFREG:raise ValueError("Directory type mismatch.")
                    put(m.filename,m.file_size,True)
                else:
                    if typ==stat.S_IFDIR:raise ValueError("File type mismatch.")
                    with z.open(m) as stream:put(m.filename,m.file_size,False,stream)
    elif kind=="tar.gz":
        with tarfile.open(archive,"r:gz") as t:
            for m in t:
                if m.isdir():put(m.name,m.size,True)
                elif m.isfile() and not m.issparse():
                    with t.extractfile(m) as stream:put(m.name,m.size,False,stream)
                else:raise ValueError("Links, sparse and special archive members refused.")
    else:raise ValueError("Unsupported archive format.")
    if not files:raise ValueError("Empty archive.")
    return {"files":files,"bytes":total}

def main():
    if len(sys.argv)!=4:raise SystemExit(2)
    try:print(json.dumps(extract(pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[2]),sys.argv[3]),sort_keys=True))
    except (ValueError,OSError,RuntimeError,tarfile.TarError,zipfile.BadZipFile,EOFError):
        print("Archive refused.",file=sys.stderr);raise SystemExit(2)

if __name__=="__main__":main()
