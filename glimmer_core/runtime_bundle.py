"""Bounded dedicated runtime tree fingerprints, cached only for unchanged metadata."""
import hashlib,os,pathlib,stat
from . import secure_files

MAX_FILES=4096
MAX_BYTES=512*1024*1024
MAX_DIRS=4096
_CACHE={}

def identity(st):
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_mode)

def snapshot(root):
    root=pathlib.Path(root);rows=[];directories=[];total=0
    with secure_files.directory_fd(root) as fd:root_id=identity(os.fstat(fd))
    for directory,dirs,files in os.walk(root,followlinks=False):
        for name in sorted(dirs+files):
            p=pathlib.Path(directory)/name;st=p.lstat();rel=p.relative_to(root).as_posix()
            if stat.S_ISDIR(st.st_mode):
                directories.append((rel,identity(st)))
                if len(directories)>MAX_DIRS:raise ValueError("Bundle directory bound.")
            elif stat.S_ISREG(st.st_mode):
                total+=st.st_size;rows.append((rel,identity(st)))
                if len(rows)>MAX_FILES or total>MAX_BYTES:raise ValueError("Bundle file/byte bound.")
            else:raise ValueError("Bundle contains symlink or special file.")
    if not rows:raise ValueError("Empty runtime bundle.")
    return root_id,tuple(sorted(directories)),tuple(sorted(rows))

def digest_file(p,expected):
    with secure_files.directory_fd(p.parent) as parent:
        fd=os.open(p.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
        with os.fdopen(fd,"rb") as f:
            if identity(os.fstat(f.fileno()))!=expected:raise ValueError("Runtime file changed.")
            h=hashlib.file_digest(f,"sha256").digest()
            if identity(os.fstat(f.fileno()))!=expected:raise ValueError("Runtime file changed.")
        if identity(os.stat(p.name,dir_fd=parent,follow_symlinks=False))!=expected:raise ValueError("Runtime file replaced.")
    return h

def tree_digest(root,snap=None):
    if snap is None:snap=snapshot(root)
    h=hashlib.sha256()
    for rel,fp in snap[2]:
        h.update(rel.encode()+b"\0"+digest_file(root/rel,fp))
    if snapshot(root)!=snap:raise ValueError("Runtime bundle changed while hashing.")
    return h.hexdigest()

def verified(root,expected):
    snap=snapshot(root);key=(str(root),expected)
    if _CACHE.get(key)==snap:return snap
    if tree_digest(root,snap)!=expected:raise ValueError("Runtime bundle fingerprint mismatch.")
    if len(_CACHE)>=8:_CACHE.clear()
    _CACHE[key]=snap
    return snap
