"""Fixed stdlib-only worker for a bounded, reviewed local staged commit.

Production entry point is called only inside the explicit offline sandbox.
The pure snapshot helpers can be exercised against disposable fixtures.
"""
import hashlib,json,os,pathlib,re,stat,subprocess,sys,tempfile

MAX_ENTRIES=8192
MAX_OBJECT_BYTES=128*1024*1024
MAX_INDEX=2*1024*1024
MAX_CHANGED=12
MAX_TEXT=10000
MAX_REVIEW=22000
OID=re.compile(r'[a-f0-9]{40}\Z')
REF=re.compile(r'refs/heads/[A-Za-z0-9][A-Za-z0-9_./-]{0,120}\Z')
SAFE_CONFIG=re.compile(r'(?:core\.(?:repositoryformatversion|bare|filemode|logallrefupdates|ignorecase|precomposeunicode|autocrlf)|user\.(?:name|email)|remote\.[a-z0-9_.-]+\.(?:url|fetch)|branch\.[a-z0-9_.-]+\.(?:remote|merge))\Z',re.I)
MODES={'100644','100755'}
BLOCKED={'commondir','gitdir','config.worktree','worktrees','modules','MERGE_HEAD','CHERRY_PICK_HEAD','REVERT_HEAD','REBASE_HEAD','rebase-apply','rebase-merge','sequencer','objects/info/alternates','objects/info/http-alternates','info/grafts','refs/replace'}

def canonical(x):return json.dumps(x,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
def sha(raw):return hashlib.sha256(raw).hexdigest()
def digest(x):return sha(canonical(x))
def identity(st):return [st.st_dev,st.st_ino]
def oid(value):
    if not isinstance(value,str) or not OID.fullmatch(value):raise ValueError('Only ordinary SHA-1 Git repositories supported.')
    return value

def owner(st):
    if st.st_uid!=os.getuid() or st.st_mode&0o022:raise ValueError('Git metadata must be owner controlled.')

def read_file(p,limit):
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        st=os.fstat(fd);owner(st)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_size>limit:raise ValueError('Unsafe or oversized Git metadata.')
        with os.fdopen(os.dup(fd),'rb') as f:raw=f.read(limit+1)
        end=os.fstat(fd);now=p.lstat()
        sig=lambda x:(x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns,x.st_ctime_ns,x.st_mode,x.st_nlink)
        if len(raw)>limit or sig(st)!=sig(end) or sig(end)!=sig(now):raise ValueError('Git metadata changed.')
        return raw
    finally:os.close(fd)

def inventory(dot,own_lock=None):
    ds=dot.lstat();owner(ds)
    if not stat.S_ISDIR(ds.st_mode):raise ValueError('Ordinary .git directory required.')
    n=0;total=0
    def walk_error(exc):raise exc
    for folder,dirs,files in os.walk(dot,followlinks=False,onerror=walk_error):
        for name in dirs+files:
            p=pathlib.Path(folder)/name;rel=p.relative_to(dot).as_posix();st=p.lstat();owner(st);n+=1
            if n>MAX_ENTRIES or rel in BLOCKED or rel.endswith('.promisor') or any(x.endswith('.lock') for x in p.relative_to(dot).parts) and not(rel=='index.lock' and own_lock==identity(st)):raise ValueError('Busy or unsupported Git metadata.')
            if stat.S_ISDIR(st.st_mode):continue
            if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:raise ValueError('Linked/special Git metadata refused.')
            total+=st.st_size
            if total>MAX_OBJECT_BYTES:raise ValueError('Selected Git metadata exceeds bound.')
    return identity(ds)

def safe_branch(raw):
    text=raw.decode('ascii','strict')
    if not text.startswith('ref: ') or not text.endswith('\n'):raise ValueError('Detached or malformed HEAD refused.')
    ref=text[5:-1]
    if not REF.fullmatch(ref) or any(x in ('.','..','') or x.startswith('.') or x.endswith('.lock') for x in ref.split('/')) or '..' in ref:raise ValueError('Unsupported symbolic HEAD.')
    return ref

def git_base(root):return ['/usr/bin/git','--no-pager','--git-dir='+str(root/'.git'),'--work-tree='+str(root),'-c','safe.directory='+str(root),'-c','core.hooksPath=/dev/null','-c','core.fsmonitor=false','-c','core.untrackedCache=false','-c','commit.gpgsign=false','-c','gc.auto=0','-c','maintenance.auto=false']
def git_env(extra=None):
    env={'PATH':'/usr/bin','HOME':'/tmp','LANG':'C.UTF-8','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_OPTIONAL_LOCKS':'0','GIT_TERMINAL_PROMPT':'0','GIT_NO_REPLACE_OBJECTS':'1','GIT_NO_LAZY_FETCH':'1','GIT_LITERAL_PATHSPECS':'1','GIT_PROTOCOL_FROM_USER':'0'}
    return env| (extra or {})
def run(root,args,extra=None,limit=MAX_INDEX,stdin=None):
    r=subprocess.run(git_base(root)+args,input=stdin,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=git_env(extra),timeout=10)
    if r.returncode or len(r.stdout)>limit:raise ValueError('Fixed Git operation failed or exceeded bound.')
    return r.stdout

def config_check(root):
    raw=run(root,['config','--local','--no-includes','--null','--list'],limit=32000)
    if raw and not raw.endswith(b'\0'):raise ValueError('Incomplete Git configuration.')
    seen={}
    for row in raw[:-1].split(b'\0') if raw else []:
        k,sep,v=row.partition(b'\n');key=k.decode('ascii','strict')
        if not sep or not SAFE_CONFIG.fullmatch(key) or len(v)>4096:raise ValueError('Unsupported Git configuration.')
        kl=key.lower()
        if kl in seen:raise ValueError('Duplicate Git configuration.')
        seen[kl]=v
    if seen.get('core.repositoryformatversion')!=b'0' or seen.get('core.bare',b'false')!=b'false':raise ValueError('Ordinary SHA-1 checkout required.')

def path_ok(path):
    if not isinstance(path,str) or not 1<=len(path)<=300 or not path.isprintable() or '\\' in path or any(x in ('','.','..','.git') for x in path.split('/')):raise ValueError('Unsafe Git path.')
    return path

def validate_index(raw):
    if not raw or not raw.endswith(b'\0'):raise ValueError('Nonempty complete index required.')
    rows=raw[:-1].split(b'\0');seen=set()
    if len(rows)>2048:raise ValueError('Index entry bound exceeded.')
    for row in rows:
        meta,sep,name=row.partition(b'\t');fields=meta.decode('ascii').split(' ')
        if not sep or len(fields)!=3 or fields[0] not in MODES or fields[2]!='0':raise ValueError('Unmerged, sparse or nonordinary index refused.')
        oid(fields[1]);p=path_ok(name.decode('utf-8','strict'))
        if p in seen:raise ValueError('Duplicate index path.')
        seen.add(p)

def entries(raw):
    if not raw or not raw.endswith(b'\0'):raise ValueError('No staged changes or incomplete listing.')
    rows=raw[:-1].split(b'\0')
    if len(rows)%2 or len(rows)//2>MAX_CHANGED:raise ValueError('Bounded ordinary staged changes required.')
    result=[];seen=set()
    for i in range(0,len(rows),2):
        f=rows[i].decode('ascii','strict').split(' ');p=path_ok(rows[i+1].decode('utf-8','strict'))
        if len(f)!=5 or not f[0].startswith(':') or f[4] not in ('A','M','D') or p in seen:raise ValueError('Unsupported staged change.')
        a,b,old,new,kind=f[0][1:],f[1],oid(f[2]),oid(f[3]),f[4];seen.add(p)
        if a not in MODES|{'000000'} or b not in MODES|{'000000'} or (a=='000000')!=(old=='0'*40) or (b=='000000')!=(new=='0'*40) or (kind=='A')!=(a=='000000') or (kind=='D')!=(b=='000000'):raise ValueError('Unsupported staged object type.')
        result.append((p,a,b,old,new,kind))
    return result

def blob(root,mode,h):
    if mode=='000000':return None
    raw=run(root,['cat-file','blob',h],limit=MAX_TEXT)
    if hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()!=h:raise ValueError('Blob identity mismatch.')
    return {'mode':mode,'oid':h,'sha256':sha(raw),'text':raw.decode('utf-8','strict')}

def critical(root):
    dot=root/'.git';head=read_file(dot/'HEAD',256);branch=safe_branch(head)
    # Initial scope requires HEAD's actual branch to have a loose ordinary ref.
    ref=read_file(dot/branch,128);parent=oid(ref.decode('ascii').strip())
    if ref!=parent.encode()+b'\n':raise ValueError('Noncanonical branch ref.')
    index=read_file(dot/'index',MAX_INDEX);config=read_file(dot/'config',32000)
    if not index.startswith(b'DIRC') or int.from_bytes(index[4:8],'big') not in (2,3):raise ValueError('Unsupported Git index format.')
    return head,branch,parent,index,config

def snapshot(root,expected,actor,own_lock=None):
    dot=root/'.git';rs=root.lstat();owner(rs)
    if not stat.S_ISDIR(rs.st_mode) or identity(rs)!=expected[0] or inventory(dot,own_lock)!=expected[1]:raise ValueError('Selected repository identity changed.')
    before=critical(root);head,branch,parent,index,config=before
    config_check(root)
    if run(root,['rev-parse','--verify','HEAD^{commit}'],limit=128).decode().strip()!=parent:raise ValueError('HEAD changed.')
    validate_index(run(root,['ls-files','--stage','--sparse','-z']))
    changes=[]
    staged=entries(run(root,['diff','--cached','--raw','-z','--no-abbrev','--no-renames','--no-ext-diff','--no-textconv',parent,'--']))
    for p,a,b,old,new,kind in staged:
        changes.append({'path':p,'kind':kind,'before':blob(root,a,old),'after':blob(root,b,new)})
    with tempfile.TemporaryDirectory(prefix='glimmer-git-preview-') as name:
        t=pathlib.Path(name);(t/'index').write_bytes(index);(t/'objects').mkdir()
        scratch={'GIT_INDEX_FILE':str(t/'index'),'GIT_OBJECT_DIRECTORY':str(t/'objects'),'GIT_ALTERNATE_OBJECT_DIRECTORIES':str(dot/'objects')}
        tree=oid(run(root,['write-tree'],scratch,limit=128).decode().strip())
        actual=entries(run(root,['diff-tree','--no-commit-id','-r','--raw','-z','--no-abbrev','--no-renames',parent,tree,'--'],scratch))
        if actual!=staged:raise ValueError('Staged listing differs from exact candidate tree.')
    if critical(root)!=before or inventory(dot,own_lock)!=expected[1]:raise ValueError('Repository changed during staging review.')
    review={'root_identity':expected,'branch':branch,'parent':parent,'tree':tree,'index_sha256':sha(index),'config_sha256':sha(config),'head_sha256':sha(head),'actor':actor,'changes':changes}
    if len(canonical(review))>MAX_REVIEW:raise ValueError('Staged review too large.')
    return review,index

def actor_of(value):
    if not isinstance(value,dict) or set(value)!={'name','email','message','timestamp'}:raise ValueError('Explicit commit metadata required.')
    for k,maximum in [('name',80),('email',160),('message',500)]:
        s=value[k]
        if not isinstance(s,str) or not 1<=len(s)<=maximum or s!=s.strip() or any(ord(x)<32 or ord(x)==127 for x in s) or any(c in s for c in '<>') or not s.isprintable():raise ValueError('Invalid commit metadata.')
    if not re.fullmatch(r'[A-Za-z0-9._+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}',value['email']):raise ValueError('Explicit valid author email required.')
    if type(value['timestamp']) is not int or not 1<=value['timestamp']<=4102444800:raise ValueError('Explicit timestamp in supported range required.')
    return value

def verify_commit(root,new,review):
    data=run(root,['cat-file','commit',new],limit=8192)
    if hashlib.sha1(b'commit '+str(len(data)).encode()+b'\0'+data).hexdigest()!=new:raise ValueError('Commit ID mismatch.')
    actor=review['actor'];who=f"{actor['name']} <{actor['email']}> {actor['timestamp']} +0000".encode('utf-8')
    want=b'tree '+review['tree'].encode()+b'\nparent '+review['parent'].encode()+b'\nauthor '+who+b'\ncommitter '+who+b'\n\n'+actor['message'].encode('utf-8')+b'\n'
    if data!=want:raise ValueError('Actual commit metadata differs from review.')

def apply(root,expected,actor,approval,*,netns,pidns):
    # Always invoked inside a sandbox with the worktree read-only, real .git
    # writable and no other user path mounted. Git's cooperating locks prevent
    # ordinary index and ref writers, not hostile processes sharing the UID.
    if root!=pathlib.Path('/work') or os.readlink('/proc/self/ns/net')==netns or os.readlink('/proc/self/ns/pid')==pidns or not os.statvfs(root).f_flag&os.ST_RDONLY or os.statvfs(root/'.git').f_flag&os.ST_RDONLY:raise ValueError('Commit sandbox unavailable.')
    dot=root/'.git'
    if identity(root.lstat())!=expected[0] or identity(dot.lstat())!=expected[1] or inventory(dot)!=expected[1]:raise ValueError('Selected Git mount changed.')
    lock=dot/'index.lock';fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);own=identity(os.fstat(fd))
    try:
        review,index=snapshot(root,expected,actor,own)
        if digest(review)!=approval:raise ValueError('Reviewed staged content changed.')
        before=critical(root)
        with tempfile.TemporaryDirectory(prefix='glimmer-git-commit-') as name:
            t=pathlib.Path(name);(t/'index').write_bytes(index)
            # Write only approved tree/commit objects; objects may remain unreachable
            # if a later ref transaction aborts. The real index remains unchanged.
            tree=oid(run(root,['write-tree'],{'GIT_INDEX_FILE':str(t/'index')},limit=128).decode().strip())
        if tree!=review['tree'] or critical(root)!=before:raise ValueError('Approved tree changed.')
        stamp=str(actor['timestamp'])+' +0000';extra={'GIT_AUTHOR_NAME':actor['name'],'GIT_AUTHOR_EMAIL':actor['email'],'GIT_COMMITTER_NAME':actor['name'],'GIT_COMMITTER_EMAIL':actor['email'],'GIT_AUTHOR_DATE':stamp,'GIT_COMMITTER_DATE':stamp}
        new=oid(run(root,['commit-tree',tree,'-p',review['parent'],'-F','-'],extra,128,(actor['message']+'\n').encode()).decode().strip())
        verify_commit(root,new,review)
        with subprocess.Popen(git_base(root)+['update-ref','--stdin'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=git_env(extra),text=True,bufsize=1) as proc:
            try:
                proc.stdin.write('start\nupdate '+review['branch']+' '+new+' '+review['parent']+'\nprepare\n');proc.stdin.flush()
                if proc.stdout.readline().strip()!='start: ok' or proc.stdout.readline().strip()!='prepare: ok':raise ValueError('Git transaction not prepared.')
                for name in ('HEAD.lock',review['branch']+'.lock'):
                    st=(dot/name).lstat();owner(st)
                    if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:raise ValueError('Expected Git lock missing.')
                if critical(root)!=before or identity(lock.lstat())!=own:raise ValueError('HEAD, index or branch changed before publication.')
                proc.stdin.write('commit\n');proc.stdin.flush()
                if proc.stdout.readline().strip()!='commit: ok':raise ValueError('Commit publication unconfirmed; inspect branch, do not retry.')
                proc.stdin.close()
                if proc.wait(timeout=5)!=0:raise ValueError('Commit publication unconfirmed; inspect branch, do not retry.')
            finally:
                if proc.poll() is None:proc.kill();proc.wait(timeout=5)
        after=critical(root)
        if after[0]!=before[0] or after[1]!=before[1] or after[2]!=new or after[3:]!=before[3:]:raise ValueError('Commit publication unconfirmed; inspect branch, do not retry.')
        verify_commit(root,new,review)
        return {'status':'committed','commit':new,'tree':tree,'parent':review['parent'],'branch':review['branch'],'approval':approval,'index_unchanged':True,'worktree_readonly':True,'remote_action':False,'model_disclosure':False}
    finally:
        try:now=lock.lstat()
        except FileNotFoundError:now=None
        if now is not None and identity(now)==own:lock.unlink()
        os.close(fd)

def main():
    try:
        raw=sys.stdin.buffer.read(32001)
        if len(raw)>32000:raise ValueError('Worker request exceeds bound.')
        request=json.loads(raw.decode('utf-8'));mode=request['mode'];root=pathlib.Path('/work');expected=request['identity'];actor=actor_of(request['actor'])
        if set(request)!={'mode','identity','actor','approval','netns','pidns'} or mode not in ('preview','apply'):raise ValueError('Invalid worker request.')
        if os.readlink('/proc/self/ns/net')==request['netns'] or os.readlink('/proc/self/ns/pid')==request['pidns']:raise ValueError('Sandbox namespaces unavailable.')
        if not os.statvfs(root).f_flag&os.ST_RDONLY or bool(os.statvfs(root/'.git').f_flag&os.ST_RDONLY)!=(mode=='preview'):raise ValueError('Sandbox filesystem scope mismatch.')
        if identity(root.lstat())!=expected[0] or identity((root/'.git').lstat())!=expected[1]:raise ValueError('Selected Git mount identity changed.')
        if mode=='preview':
            if request['approval'] is not None:raise ValueError('Preview cannot apply.')
            result,_=snapshot(root,expected,actor);out={'review':result,'approval':digest(result),'status':'review_ready','worktree_readonly':True,'remote_action':False,'model_disclosure':False}
        else:
            if not isinstance(request['approval'],str) or not re.fullmatch('[a-f0-9]{64}',request['approval']):raise ValueError('Exact review approval required.')
            out=apply(root,expected,actor,request['approval'],netns=request['netns'],pidns=request['pidns'])
        print(json.dumps(out,ensure_ascii=True,separators=(',',':')));return 0
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,UnicodeError,subprocess.SubprocessError,RecursionError):
        print('Staged Git operation refused or unconfirmed; inspect branch, do not retry blindly.',file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
