"""Explicit staged-only local Git commit: review exact bytes, then approve."""
import argparse,hashlib,hmac,json,os,pathlib,re,signal,subprocess,sys,tempfile,uuid
from . import project_git as g,project_git_diff as diff,project_capabilities as caps,secure_files,router,git_commit_worker as worker,model_profiles
from .cli import bounded_input

MAX_WORKER=64000

def invocation(root,fd,identity,actor,mode,approval=None):
    g.q.check_dependencies()
    if not (g.q.SYSTEM/'git').is_file():raise ValueError('System Git unavailable.')
    source=secure_files.read(str(pathlib.Path(__file__).absolute().with_name('git_commit_worker.py')),MAX_WORKER).decode('utf-8','strict')
    unit='glimmer-qa-git-commit-'+uuid.uuid4().hex+'.scope'
    argv=['/usr/bin/python3','-I','-B','-c',source]
    cmd=g.q.isolated_command(pathlib.Path('.'),unit,argv)
    if mode=='apply':
        # The selected root is already anchored by g.selected. The worker first
        # verifies actual mount identities and readonly worktree before any write.
        pos=cmd.index('--',cmd.index(str(g.q.SYSTEM/'bwrap')));cmd[pos:pos]=['--bind','.git','/work/.git']
    req=worker.canonical({'mode':mode,'identity':identity,'actor':actor,'approval':approval,'netns':os.readlink('/proc/self/ns/net'),'pidns':os.readlink('/proc/self/ns/pid')})
    with tempfile.TemporaryFile() as output:
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=output,stderr=subprocess.STDOUT,start_new_session=True)
        try:proc.communicate(req,timeout=35)
        except subprocess.TimeoutExpired:
            try:subprocess.run([str(g.q.SYSTEM/'systemctl'),'--user','stop',unit],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=3,check=False)
            except (OSError,subprocess.TimeoutExpired):pass
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            proc.wait(timeout=3);raise ValueError('Git operation timed out; inspect actual branch before retrying.')
        output.seek(0);raw=output.read(g.q.MAX_OUTPUT+1)
    if proc.returncode or len(raw)>g.q.MAX_OUTPUT:raise ValueError('Offline Git operation refused or unconfirmed.')
    return model_profiles.parse_arguments(raw.decode('utf-8','strict'))

def selected_identity(fd):
    dot=os.open('.git',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
    try:return [worker.identity(os.fstat(fd)),worker.identity(os.fstat(dot))]
    finally:os.close(dot)

def ensure_scope(root,fd,identity):
    if selected_identity(fd)!=identity or g.nested_mounts(root):raise ValueError('Git scope changed.')
    diff.no_alternates(fd)
    with secure_files.directory_fd(root) as check:
        if selected_identity(check)!=identity:raise ValueError('Selected directory changed.')

def checked_review(result,identity,actor):
    if not isinstance(result,dict) or set(result)!={'review','approval','status','worktree_readonly','remote_action','model_disclosure'} or result['status']!='review_ready' or result['worktree_readonly'] is not True or result['remote_action'] is not False or result['model_disclosure'] is not False:raise ValueError('Invalid review response.')
    r=result['review']
    caps.exact(r,'root_identity branch parent tree index_sha256 config_sha256 head_sha256 actor changes')
    if r['root_identity']!=identity or r['actor']!=actor or worker.digest(r)!=result['approval'] or len(worker.canonical(r))>worker.MAX_REVIEW:raise ValueError('Review identity mismatch.')
    worker.oid(r['parent']);worker.oid(r['tree']);worker.safe_branch(('ref: '+r['branch']+'\n').encode('ascii'))
    for key in ('index_sha256','config_sha256','head_sha256'):
        if not isinstance(r[key],str) or not re.fullmatch('[a-f0-9]{64}',r[key]):raise ValueError('Invalid reviewed metadata digest.')
    if not isinstance(r['changes'],list) or not 1<=len(r['changes'])<=worker.MAX_CHANGED:raise ValueError('Invalid staged changes.')
    seen=set()
    for row in r['changes']:
        caps.exact(row,'path kind before after');path=row['path'];diff.selected_path(path)
        if path in seen or row['kind'] not in ('A','M','D') or (row['kind']=='A')!=(row['before'] is None) or (row['kind']=='D')!=(row['after'] is None):raise ValueError('Invalid reviewed file change.')
        seen.add(path)
        for entry in (row['before'],row['after']):
            if entry is None:continue
            caps.exact(entry,'mode oid sha256 text');worker.oid(entry['oid'])
            if not isinstance(entry['text'],str) or entry['mode'] not in worker.MODES:raise ValueError('Reviewed ordinary text required.')
            raw=entry['text'].encode('utf-8');diff.checked_text(raw)
            if len(raw)>worker.MAX_TEXT or hashlib.sha256(raw).hexdigest()!=entry['sha256'] or hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()!=entry['oid']:raise ValueError('Reviewed text digest mismatch.')
    return result

def execute(root,actor,*,approval=None,confirm=False):
    if confirm is not True:raise ValueError('Explicit local repository review or commit confirmation required.')
    actor=worker.actor_of(actor)
    if router.contains_secret(actor['name']+' '+actor['email']+' '+actor['message']):raise ValueError('Potentially sensitive metadata refused.')
    if approval is not None and (not isinstance(approval,str) or not re.fullmatch('[a-f0-9]{64}',approval)):raise ValueError('Exact review approval required.')
    p=caps.root_path(root)
    with g.selected(p) as (fd,before):
        identity=selected_identity(fd);ensure_scope(p,fd,identity)
        result=checked_review(invocation(p,fd,identity,actor,'preview'),identity,actor)
        ensure_scope(p,fd,identity)
        if g.metadata(fd)!=before:raise ValueError('Git metadata changed during preview.')
        if approval is None:return result
        if not hmac.compare_digest(approval,result['approval']):raise ValueError('Reviewed staged content changed.')
        r=invocation(p,fd,identity,actor,'apply',approval);ensure_scope(p,fd,identity)
        caps.exact(r,'status commit tree parent branch approval index_unchanged worktree_readonly remote_action model_disclosure')
        review=result['review'];worker.oid(r['commit'])
        if r['status']!='committed' or r['tree']!=review['tree'] or r['parent']!=review['parent'] or r['branch']!=review['branch'] or r['approval']!=approval or r['index_unchanged'] is not True or r['worktree_readonly'] is not True or r['remote_action'] is not False or r['model_disclosure'] is not False:raise ValueError('Commit result unconfirmed; inspect actual branch.')
        return r

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['preview','apply']);p.add_argument('--root',required=True);p.add_argument('--approve');p.add_argument('--confirm-inspection',action='store_true');p.add_argument('--confirm-commit',action='store_true');a=p.parse_args()
    try:
        if a.action=='preview' and (not a.confirm_inspection or a.confirm_commit or a.approve is not None):raise ValueError('Explicit preview only.')
        if a.action=='apply' and (not a.confirm_commit or a.confirm_inspection or not a.approve):raise ValueError('Explicit approved commit required.')
        actor=model_profiles.parse_arguments(bounded_input(3000));r=execute(a.root,actor,approval=a.approve,confirm=True);print(json.dumps(r,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,UnicodeError,RecursionError):
        print('Staged Git operation refused or unconfirmed; inspect actual branch before retrying.',file=sys.stderr);return 2
