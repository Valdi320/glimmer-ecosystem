"""Offline verified source installation into a fresh version-specific directory."""
import argparse
import ctypes
import hashlib
import pathlib
import re
import shutil
import stat
import os
import sys
import uuid
from . import secure_files

MANIFEST = "MANIFEST.sha256"
MAX_MANIFEST = 256_000
MAX_FILES = 512
MAX_FILE = 8 * 1024 * 1024
MAX_TOTAL = 32 * 1024 * 1024
HASH = re.compile(r"[0-9a-f]{64}\Z")
PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,119}\Z")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:rc[0-9]+)?\Z")

def safe_path(name):
    if not isinstance(name,str) or not name or len(name)>400:
        raise ValueError("Invalid manifest path.")
    parts=name.split("/")
    if len(parts)>8 or any(not PART.fullmatch(p) and p!=".gitignore" for p in parts):
        raise ValueError("Invalid manifest path.")
    if MANIFEST in parts or any(p in (".git","__pycache__") for p in parts):
        raise ValueError("Reserved manifest path.")
    return pathlib.PurePosixPath(name)

def read_regular(root,relative,maximum):
    path=root.joinpath(*relative.parts)
    with secure_files.directory_fd(path.parent) as parent:
        raw,info=secure_files.read_at(parent,path.name,maximum,with_stat=True)
        if info.st_nlink!=1: raise ValueError("Hardlinked source refused.")
    return raw

def parse_manifest(raw,expected):
    if not isinstance(expected,str) or not HASH.fullmatch(expected) or hashlib.sha256(raw).hexdigest()!=expected:
        raise ValueError("Manifest hash does not match the independently supplied digest.")
    rows={}
    for line in raw.decode("utf-8").splitlines():
        if len(line)<67 or line[64:66]!="  " or not HASH.fullmatch(line[:64]):
            raise ValueError("Invalid manifest row.")
        path=safe_path(line[66:])
        if path in rows or len(rows)>=MAX_FILES: raise ValueError("Duplicate or too many manifest rows.")
        rows[path]=line[:64]
    if not rows or pathlib.PurePosixPath("glimmer_core/__init__.py") not in rows or pathlib.PurePosixPath("glimmer") not in rows:
        raise ValueError("Incomplete Glimmer source manifest.")
    return rows

def verify_tree(root,expected):
    root=pathlib.Path(root)
    if not root.is_absolute(): raise ValueError("Absolute source required.")
    raw=read_regular(root,pathlib.PurePosixPath(MANIFEST),MAX_MANIFEST)
    rows=parse_manifest(raw,expected)
    found=set()
    # Enumerate exactly the clean extracted archive, never the live checkout.
    for top,dirs,files in os.walk(root,followlinks=False):
        for name in dirs+files:
            p=pathlib.Path(top)/name; info=p.lstat()
            if stat.S_ISLNK(info.st_mode) or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                raise ValueError("Unexpected or linked source entry.")
            if stat.S_ISREG(info.st_mode):
                found.add(pathlib.PurePosixPath(p.relative_to(root).as_posix()))
                if len(found)>MAX_FILES+1:raise ValueError("Too many source files.")
    if found != set(rows)|{pathlib.PurePosixPath(MANIFEST)}:
        raise ValueError("Source archive contains missing or unlisted files.")
    data={}; total=0
    for p,digest in rows.items():
        content=read_regular(root,p,MAX_FILE)
        total+=len(content)
        if total>MAX_TOTAL or hashlib.sha256(content).hexdigest()!=digest:
            raise ValueError("Source checksum or total size mismatch.")
        data[p]=content
    return raw,data

def rename_no_replace(parent,old,new):
    libc=ctypes.CDLL(None,use_errno=True)
    fn=getattr(libc,"renameat2",None)
    if fn is None:raise RuntimeError("Atomic no-replace installation unavailable.")
    fn.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
    fn.restype=ctypes.c_int
    if fn(parent,os.fsencode(old),parent,os.fsencode(new),1):
        err=ctypes.get_errno();raise OSError(err,os.strerror(err))

def install(source,prefix,expected):
    source=pathlib.Path(source);prefix=pathlib.Path(prefix)
    if not prefix.is_absolute():
        raise ValueError("Absolute existing installation parent required.")
    raw,data=verify_tree(source,expected)
    version_text=data[pathlib.PurePosixPath("glimmer_core/__init__.py")].decode("utf-8")
    versions=re.findall(r'^__version__="([^"\n]+)"$',version_text,re.M)
    if len(versions)!=1 or not VERSION.fullmatch(versions[0]):raise ValueError("Invalid source version.")
    name="glimmer-core-"+versions[0]
    # Only an explicit existing parent; refuse symlinks, never write HOME implicitly.
    with secure_files.directory_fd(prefix) as parent:
        try:os.stat(name,dir_fd=parent,follow_symlinks=False)
        except FileNotFoundError:pass
        else:raise FileExistsError("Version already exists, not overwritten.")
        temp=".glimmer-install-"+uuid.uuid4().hex
        os.mkdir(temp,0o700,dir_fd=parent)
        work=prefix/temp
        try:
            for relative,content in data.items():
                target=work.joinpath(*relative.parts)
                target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
                secure_files.write_new(target,content)
                if relative==pathlib.PurePosixPath("glimmer"):
                    os.chmod(target,0o700,follow_symlinks=False)
            secure_files.write_new(work/MANIFEST,raw)
            verify_tree(work,expected)
            rename_no_replace(parent,temp,name)
            os.fsync(parent)
        finally:
            # Remove only this invocation's uncommitted staging directory; never a version.
            try:shutil.rmtree(temp,dir_fd=parent)
            except FileNotFoundError:pass
    return prefix/name

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("verify","copy"))
    parser.add_argument("--source",required=True)
    parser.add_argument("--manifest-sha256",required=True)
    parser.add_argument("--prefix")
    args=parser.parse_args()
    try:
        if args.action=="verify":
            if args.prefix:raise ValueError("Verify makes no installation.")
            _,data=verify_tree(args.source,args.manifest_sha256)
            print("Verified",len(data),"files; no installation.")
        else:
            if not args.prefix:raise ValueError("Explicit existing parent required.")
            result=install(args.source,args.prefix,args.manifest_sha256)
            print("Installed:",result)
        return 0
    except (ValueError,OSError,RuntimeError,UnicodeError):
        print("Installation refused or not verified; no existing version replaced.",file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
