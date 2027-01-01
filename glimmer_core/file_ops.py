"""Owner-reviewed local file copy and directory creation."""
import argparse,contextlib,ctypes,hashlib,hmac,json,os,pathlib,re,stat,sys
from . import project_capabilities as caps,secure_files,router,project_git,model_profiles
from .cli import bounded_input

MAX_FILE=32*1024*1024
HASH=re.compile(r"[a-f0-9]{64}\Z")

def sha(raw):return hashlib.sha256(raw).hexdigest()

def fd_identity(fd):return caps.inode(os.fstat(fd))

def owned_parent(fd):
    st=os.fstat(fd)
    if st.st_uid!=os.getuid() or st.st_mode&0o022:raise ValueError("Owner-controlled non-group/world-writable directory required.")
    return caps.inode(st)

def absent(fd,name):
    try:os.stat(name,dir_fd=fd,follow_symlinks=False)
    except FileNotFoundError:return
    raise FileExistsError("Destination must not exist.")

def open_scope(stack,root,path):
    p=caps.root_path(root);parts=caps.rel(path)
    rfd=stack.enter_context(secure_files.directory_fd(p));rid=owned_parent(rfd)
    if project_git.nested_mounts(p):raise ValueError("Nested mount refused; select it as its own root.")
    fd=stack.enter_context(caps.relative_dir(rfd,parts[:-1]));pid=owned_parent(fd)
    return p,parts,rfd,fd,rid,pid

def recheck_scope(scope):
    p,parts,rfd,fd,rid,pid=scope
    if owned_parent(rfd)!=rid or owned_parent(fd)!=pid or project_git.nested_mounts(p):raise ValueError("Selected directory changed.")
    with secure_files.directory_fd(p) as newroot:
        if owned_parent(newroot)!=rid:raise ValueError("Selected root changed.")
        with caps.relative_dir(newroot,parts[:-1]) as parent:
            if owned_parent(parent)!=pid:raise ValueError("Selected parent changed.")

def raw_source(scope):
    name=scope[1][-1];fd=scope[3];raw,st,label=secure_files.patch_read_at(fd,name,MAX_FILE)
    # Bytes never leave the approved local directories. Refuse common text
    # credential patterns, but do not describe this as a DLP guarantee.
    try:text=raw.decode("utf-8","strict")
    except UnicodeError:text=None
    if text is not None and router.contains_secret(text):raise ValueError("Potentially sensitive text refused.")
    return raw,st,label

def receipt(st,raw,label):
    return {"file_identity":list(secure_files.patch_identity(st)),"bytes":len(raw),"sha256":sha(raw),
            "mode_octal":format(stat.S_IMODE(st.st_mode),"04o"),"selinux_label_sha256":sha(label) if label else None}

def publish_open_file(fd,dest_fd,name):
    # The source is an already verified anonymous inode, never a pathname.
    # linkat is atomic and refuses an existing destination. No named-stage fallback.
    libc=ctypes.CDLL(None,use_errno=True);fn=getattr(libc,"linkat",None)
    if fn is None:raise ValueError("File-descriptor publication unavailable.")
    fn.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_int];fn.restype=ctypes.c_int
    if fn(fd,b"",dest_fd,os.fsencode(name),0x1000)!=0:
        e=ctypes.get_errno()
        # Unprivileged Linux may require the fixed proc FD spelling. It still
        # refers to our open anonymous inode rather than a mutable staged name.
        if e not in (1,2,95):raise OSError(e,os.strerror(e))
        proc=os.fsencode(f"/proc/self/fd/{fd}")
        if caps.inode(os.stat(proc))!=fd_identity(fd):raise ValueError("Open file descriptor path mismatch.")
        if fn(-100,proc,dest_fd,os.fsencode(name),0x400)!=0:
            e=ctypes.get_errno();raise OSError(e,os.strerror(e))

@contextlib.contextmanager
def prepared(data):
    if not isinstance(data,dict) or data.get("action") not in ("mkdir","copy"):raise ValueError("Only reviewed copy or directory creation is supported; move requires manual action.")
    action=data["action"];caps.exact(data,"action destination_root destination"+(" source_root source" if action!="mkdir" else ""))
    with contextlib.ExitStack() as stack:
        dest=open_scope(stack,data["destination_root"],data["destination"]);absent(dest[3],dest[1][-1])
        rev={"operation":data,"destination_root_identity":dest[4],"destination_parent_identity":dest[5],"existing_destination":False}
        src=None;raw=st=label=None
        if action!="mkdir":
            src=open_scope(stack,data["source_root"],data["source"]);raw,st,label=raw_source(src)
            if src[5]==dest[5] and src[1][-1]==dest[1][-1]:raise ValueError("Source and destination are identical.")
            same=os.fstat(src[3]).st_dev==os.fstat(dest[3]).st_dev
            rev.update({"source_root_identity":src[4],"source_parent_identity":src[5],"source":receipt(st,raw,label),"same_filesystem":same})
        rev["approval"]=sha(caps.canonical(rev))
        yield rev,src,dest,raw,st,label

def preview(data):
    with prepared(data) as (rev,src,dest,raw,st,label):
        recheck_scope(dest)
        if src is not None:recheck_scope(src)
        return rev|{"status":"review_ready","execution_performed":False,"model_disclosure":False}

def recheck(src,dest,raw,st,label):
    recheck_scope(src);recheck_scope(dest);absent(dest[3],dest[1][-1])
    raw2,st2,label2=raw_source(src)
    if raw2!=raw or secure_files.patch_identity(st2)!=secure_files.patch_identity(st) or label2!=label:
        raise ValueError("Source changed; review again.")

def copy_reviewed(src,dest,raw,st,label):
    df=dest[3];name=dest[1][-1]
    if not hasattr(os,"O_TMPFILE"):raise ValueError("Anonymous staging is unavailable; copy refused.")
    fd=os.open(".",os.O_RDWR|os.O_TMPFILE|os.O_CLOEXEC,0o600,dir_fd=df)
    try:
        tid=fd_identity(fd);os.fchmod(fd,0o600)
        with os.fdopen(os.dup(fd),"wb") as out:out.write(raw);out.flush();os.fsync(out.fileno())
        os.lseek(fd,0,os.SEEK_SET)
        with os.fdopen(os.dup(fd),"rb") as inp:check=inp.read(MAX_FILE+1)
        ts=os.fstat(fd)
        if check!=raw or caps.inode(ts)!=tid or ts.st_nlink!=0 or stat.S_IMODE(ts.st_mode)!=0o600:
            raise ValueError("Anonymous staged copy unconfirmed.")
        recheck(src,dest,raw,st,label)
        publish_open_file(fd,df,name);os.fsync(df)
        actual,ds=secure_files.read_at(df,name,MAX_FILE,with_stat=True)
        if actual!=raw or caps.inode(ds)!=tid or ds.st_nlink!=1 or stat.S_IMODE(ds.st_mode)!=0o600:
            raise ValueError("Published copy unconfirmed; original preserved.")
        recheck_scope(dest)
        return {"status":"copied","sha256":sha(raw),"bytes":len(raw),"source_preserved":True,"destination_mode":"0600","metadata_preserved":False}
    finally:os.close(fd)

def apply(data,approval,*,confirm=False):
    if confirm is not True or not isinstance(approval,str) or not HASH.fullmatch(approval):raise ValueError("Explicit reviewed file operation required.")
    with prepared(data) as (rev,src,dest,raw,st,label):
        if not hmac.compare_digest(approval,rev["approval"]):raise ValueError("Reviewed file operation changed.")
        if data["action"]=="mkdir":
            recheck_scope(dest);absent(dest[3],dest[1][-1]);os.mkdir(dest[1][-1],0o700,dir_fd=dest[3]);os.fsync(dest[3])
            with secure_files.directory_fd(dest[0].joinpath(*dest[1])) as child:
                owner=os.fstat(child)
                if owner.st_uid!=os.getuid() or stat.S_IMODE(owner.st_mode)!=0o700:raise ValueError("Created directory unconfirmed.")
                recheck_scope(dest)
            result={"status":"directory_created","mode":"0700"}
        else:result=copy_reviewed(src,dest,raw,st,label)
        return result|{"approval":approval,"model_disclosure":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("action",choices=("preview","apply"));parser.add_argument("--approve");parser.add_argument("--confirm-write",action="store_true");a=parser.parse_args()
    try:
        packet=model_profiles.parse_arguments(bounded_input(5000))
        if a.action=="preview":
            if a.approve or a.confirm_write:raise ValueError("Preview cannot mutate.")
            result=preview(packet)
        else:result=apply(packet,a.approve,confirm=a.confirm_write)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,RecursionError):
        print("File operation refused or unconfirmed; no overwrite or unreviewed retry.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
