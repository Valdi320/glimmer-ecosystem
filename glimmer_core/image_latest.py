"""Select recent image artifacts in one explicit local directory, without viewing them."""
import argparse,hashlib,json,os,stat,sys
from . import project_capabilities as caps,project_git,secure_files

MAX_ENTRIES=256
MAX_BYTES=12*1024*1024
FORMATS={'.png':'PNG','.jpg':'JPEG','.jpeg':'JPEG','.webp':'WEBP'}

def identity(st):return (st.st_dev,st.st_ino,st.st_mode,st.st_nlink,st.st_uid,st.st_size,st.st_mtime_ns,st.st_ctime_ns)

def signature(raw,kind):
    if kind=='PNG':return raw.startswith(b'\x89PNG\r\n\x1a\n')
    if kind=='JPEG':return raw.startswith(b'\xff\xd8\xff') and raw.endswith(b'\xff\xd9')
    if kind=='WEBP':return len(raw)>=12 and raw[:4]==b'RIFF' and raw[8:12]==b'WEBP' and int.from_bytes(raw[4:8],'little')+8==len(raw)
    return False

def inventory(fd):
    files=[];seen=0;excluded=0
    with os.scandir(fd) as entries:
        for entry in entries:
            seen+=1
            if seen>MAX_ENTRIES:raise ValueError('Directory entry bound exceeded; select a smaller directory.')
            name=entry.name;kind=FORMATS.get(os.path.splitext(name)[1].lower())
            if not kind or not caps.safe_name(name):excluded+=1;continue
            st=entry.stat(follow_symlinks=False)
            if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_uid!=os.getuid() or not 1<=st.st_size<=MAX_BYTES:
                excluded+=1;continue
            files.append((name,kind,identity(st)))
    return sorted(files,key=lambda row:(-row[2][6],row[0])),seen,excluded

def latest(root,*,limit=1,confirm=False):
    if confirm is not True or type(limit) is not int or not 1<=limit<=5:raise ValueError('Explicit bounded local inspection required.')
    p=caps.root_path(root)
    with secure_files.directory_fd(p) as fd:
        if project_git.nested_mounts(p):raise ValueError('Nested mount refused.')
        rid=caps.inode(os.fstat(fd));before=inventory(fd);selected=[];invalid=0;checked=0
        # Never read more than five candidates, even when some have wrong signatures.
        for name,kind,observed in before[0][:5]:
            raw,st=secure_files.read_at(fd,name,MAX_BYTES,with_stat=True);checked+=1
            if identity(st)!=observed:raise ValueError('Image artifact changed during inspection.')
            if not signature(raw,kind):invalid+=1;continue
            selected.append({'path':name,'format':kind,'bytes':len(raw),'mtime_ns':st.st_mtime_ns,'sha256':hashlib.sha256(raw).hexdigest()})
            if len(selected)==limit:break
        if inventory(fd)!=before or project_git.nested_mounts(p):raise ValueError('Directory inventory changed during inspection.')
        with secure_files.directory_fd(p) as current:
            if caps.inode(os.fstat(current))!=rid:raise ValueError('Directory changed during inspection.')
        for row in selected:
            raw,st=secure_files.read_at(fd,row['path'],MAX_BYTES,with_stat=True)
            if identity(st)!=next(x[2] for x in before[0] if x[0]==row['path']) or hashlib.sha256(raw).hexdigest()!=row['sha256']:
                raise ValueError('Selected image changed during inspection.')
    return {'status':'observed','results':selected,'entries':before[1],'eligible':len(before[0]),'excluded':before[2],'checked':checked,'invalid_signatures':invalid,'selection_complete':checked==len(before[0]),'signature_only':True,'image_decoded':False,'model_disclosure':False,'atomic_snapshot':False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True);p.add_argument('--limit',type=int,default=1);p.add_argument('--confirm-inspection',action='store_true');a=p.parse_args()
    try:print(json.dumps(latest(a.root,limit=a.limit,confirm=a.confirm_inspection),ensure_ascii=True));return 0
    except (ValueError,OSError,UnicodeError,TypeError,RuntimeError,RecursionError):print('Local image selection refused or unconfirmed.',file=sys.stderr);return 2
