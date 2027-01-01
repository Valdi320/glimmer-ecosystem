"""Reviewed offline literal PNG lettering, with exact outside-pixel conservation."""
import argparse,contextlib,hashlib,hmac,json,os,pathlib,re,stat,sys,tempfile
from . import code_qa as q,file_ops as f,image_label_pixels as pixels,project_capabilities as caps,router,secure_files,model_profiles
from .cli import bounded_input

ENGINE=pathlib.Path("/usr/bin/magick")
COLOR=re.compile(r"#[a-fA-F0-9]{6}\Z")
WORKER=q.PREFLIGHT+"""
import hashlib
def verified(path,digest):
    with open(path,'rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()==digest
exe,engine_sha,font,font_sha,text,pt,fg,bg=sys.argv[3:]
assert verified(exe,engine_sha) and verified(font,font_sha)
os.environ['MAGICK_THREAD_LIMIT']='1'
os.execv(exe,[exe,'-limit','memory','128MiB','-limit','map','128MiB','-limit','disk','0','-limit','thread','1','-background',bg,'-fill',fg,'-font',font,'-pointsize',pt,'label:'+text,'-depth','8','-define','png:exclude-chunks=all','PNG24:/work/tile.png'])
"""

def validate(v):
    caps.exact(v,"root source destination rectangle text pointsize foreground background engine_sha256 font font_sha256")
    caps.root_path(v["root"]);caps.rel(v["source"]);caps.rel(v["destination"])
    if any(pathlib.PurePosixPath(v[k]).suffix.lower()!=".png" for k in ("source","destination")) or v["source"]==v["destination"]:
        raise ValueError("Select distinct source and destination PNG.")
    r=v["rectangle"]
    if not isinstance(r,list) or len(r)!=4 or any(type(n) is not int or n<0 or n>4096 for n in r) or min(r[2:])<1:
        raise ValueError("Invalid rectangle.")
    t=v["text"]
    if not isinstance(t,str) or not 1<=len(t)<=500 or not t.strip() or any(not(c=="\n" or (32<=ord(c)<=255 and c.isprintable())) for c in t) or any(c in t for c in "\\%@") or t.count("\n")>8 or router.contains_secret(t):
        raise ValueError("Bounded printable Latin-1 literal text required.")
    if type(v["pointsize"]) is not int or not 8<=v["pointsize"]<=128:
        raise ValueError("Point size outside limits.")
    if any(not isinstance(v[c],str) or not COLOR.fullmatch(v[c]) for c in ("foreground","background")) or v["foreground"].lower()==v["background"].lower():
        raise ValueError("Distinct RGB colors required.")
    if any(not isinstance(v[k],str) or not f.HASH.fullmatch(v[k]) for k in ("engine_sha256","font_sha256")):
        raise ValueError("Explicit engine and font fingerprints required.")
    font=pathlib.Path(v["font"])
    if not isinstance(v["font"],str) or str(font)!=v["font"] or not font.is_relative_to("/usr/share/fonts") or ".." in font.parts or font.suffix.lower() not in (".ttf",".otf"):
        raise ValueError("Select a trusted system font.")
    return v

def pinned(path,expected):
    with secure_files.directory_fd(path.parent) as fd:
        raw,st=secure_files.read_at(fd,path.name,32*1024*1024,with_stat=True)
    if st.st_uid!=0 or st.st_mode&0o022 or f.sha(raw)!=expected:
        raise ValueError("Trusted system file fingerprint mismatch.")
    return list(secure_files.patch_identity(st))

def dependencies(v):
    return {"engine":pinned(ENGINE,v["engine_sha256"]),"font":pinned(pathlib.Path(v["font"]),v["font_sha256"])}

def clean_render(step):
    # Hex RGB values do not require ImageMagick's named-color database.
    # This exact observed warning is harmless inside the minimal /etc;
    # every other warning, nonzero or truncated output still refuses.
    lines=step["output"].splitlines()
    known="magick: unable to access configure file `colors.xml' @ warning/configure.c/GetConfigureOptions/722."
    return step["returncode"]==0 and not step["timeout"] and not step["output_incomplete"] and lines in (["GLIMMER_SANDBOX_OK"],["GLIMMER_SANDBOX_OK",known])

def render(v):
    q.check_dependencies()
    with tempfile.TemporaryDirectory(prefix="glimmer-label-") as directory:
        work=pathlib.Path(directory)
        argv=["/usr/bin/python3","-I","-B","-u","-c",WORKER,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid"),str(ENGINE),v["engine_sha256"],v["font"],v["font_sha256"],v["text"],str(v["pointsize"]),v["foreground"],v["background"]]
        step=q.run_isolated(work,argv,writable=True,timeout=15,label="local_lettering")
        if not clean_render(step):
            raise ValueError("Offline lettering renderer unavailable or refused.")
        with secure_files.directory_fd(work) as fd:
            raw=secure_files.read_at(fd,"tile.png",pixels.MAX_BYTES)
        return raw

@contextlib.contextmanager
def prepare(packet):
    v=validate(packet)
    with contextlib.ExitStack() as stack:
        src=f.open_scope(stack,v["root"],v["source"]);dst=f.open_scope(stack,v["root"],v["destination"])
        f.absent(dst[3],dst[1][-1])
        raw,st,label=f.raw_source(src);known=dependencies(v)
        header,metadata=pixels.structure(raw);pixels.inside(v["rectangle"],header[0],header[1])
        tile=render(v);output,details=pixels.compose(raw,tile,v["rectangle"],v["background"],v["foreground"])
        f.recheck(src,dst,raw,st,label)
        if dependencies(v)!=known:raise ValueError("Renderer changed during preview.")
        rev={"request":v,"source":f.receipt(st,raw,label),"source_root_identity":src[4],"source_parent_identity":src[5],"destination_root_identity":dst[4],"destination_parent_identity":dst[5],"dependencies":known,"output_sha256":f.sha(output),"tile_sha256":f.sha(tile),"details":details}
        rev["approval"]=f.sha(caps.canonical(rev))
        yield rev,src,dst,raw,st,label,output

def preview(packet):
    with prepare(packet) as (rev,*_):
        return rev|{"status":"review_ready","destination_created":False,"model_disclosure":False}

def apply(packet,approval,*,confirm=False):
    if confirm is not True or not isinstance(approval,str) or not f.HASH.fullmatch(approval):raise ValueError("Explicit exact approval required.")
    with prepare(packet) as (rev,src,dst,raw,st,label,output):
        if not hmac.compare_digest(approval,rev["approval"]):raise ValueError("Review differs; no output written.")
        if not hasattr(os,"O_TMPFILE"):raise ValueError("Anonymous publication unavailable.")
        fd=os.open(".",os.O_RDWR|os.O_TMPFILE|os.O_CLOEXEC,0o600,dir_fd=dst[3])
        try:
            tid=f.fd_identity(fd);os.fchmod(fd,0o600)
            with os.fdopen(os.dup(fd),"wb") as stream:stream.write(output);stream.flush();os.fsync(stream.fileno())
            os.lseek(fd,0,os.SEEK_SET)
            with os.fdopen(os.dup(fd),"rb") as stream:check=stream.read(pixels.MAX_BYTES+1)
            fs=os.fstat(fd)
            if check!=output or f.fd_identity(fd)!=tid or fs.st_nlink!=0 or stat.S_IMODE(fs.st_mode)!=0o600:raise ValueError("Staged output mismatch.")
            f.recheck(src,dst,raw,st,label)
            if dependencies(packet)!=rev["dependencies"]:raise ValueError("Renderer changed after review.")
            f.publish_open_file(fd,dst[3],dst[1][-1]);os.fsync(dst[3])
            actual,ds=secure_files.read_at(dst[3],dst[1][-1],pixels.MAX_BYTES,with_stat=True)
            if actual!=output or caps.inode(ds)!=tid or ds.st_nlink!=1:raise ValueError("Output unconfirmed; original preserved.")
            f.recheck_scope(dst)
            return {"status":"label_created","approval":approval,"sha256":rev["output_sha256"],"details":rev["details"],"source_preserved":True,"model_disclosure":False,"visual_quality_certified":False}
        finally:os.close(fd)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("action",choices=("preview","apply"));parser.add_argument("--approve");parser.add_argument("--confirm-write",action="store_true");a=parser.parse_args()
    try:
        packet=model_profiles.parse_arguments(bounded_input(8000))
        if a.action=="preview":
            if a.approve or a.confirm_write:raise ValueError("Preview cannot write to selected project.")
            result=preview(packet)
        else:result=apply(packet,a.approve,confirm=a.confirm_write)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,UnicodeError,RecursionError,OverflowError):
        print("Image label refused or unconfirmed; no overwrite or host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
