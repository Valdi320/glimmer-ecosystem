"""Durable, explicit one-shot jobs for the existing fixed quality adapters."""
import argparse,contextlib,fcntl,hashlib,hmac,json,os,stat,sys
from . import file_ops,model_profiles,quality_dispatch as quality,secure_files
from .session_store import Store,session_id
from .cli import bounded_input

MAX_JOBS=32
MAX_RECEIPT=192_000
RUN_LOCK='.quality-worker.lock'

def encode(obj):
    raw=quality.canonical(obj)
    if len(raw)>MAX_RECEIPT:raise ValueError('Job receipt exceeds bound.')
    return raw

def ident(st):return st.st_dev,st.st_ino

def read(parent,name):
    raw,st=secure_files.read_at(parent,name,MAX_RECEIPT,private=True,with_stat=True)
    if st.st_nlink!=1:raise ValueError('Linked receipt refused.')
    obj=model_profiles.parse_arguments(raw.decode('utf-8'))
    if encode(obj)!=raw:raise ValueError('Noncanonical job record.')
    return obj

def optional(parent,name):
    try:return read(parent,name)
    except FileNotFoundError:return None

def publish(parent,name,obj):
    raw=encode(obj)
    if not hasattr(os,'O_TMPFILE'):raise ValueError('Anonymous publication unavailable.')
    fd=os.open('.',os.O_RDWR|os.O_TMPFILE|os.O_CLOEXEC,0o600,dir_fd=parent)
    try:
        os.fchmod(fd,0o600);inode=ident(os.fstat(fd))
        with os.fdopen(os.dup(fd),'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        os.lseek(fd,0,os.SEEK_SET)
        with os.fdopen(os.dup(fd),'rb') as f:actual=f.read(MAX_RECEIPT+1)
        if actual!=raw or os.fstat(fd).st_nlink!=0:raise ValueError('Staged receipt unconfirmed.')
        file_ops.publish_open_file(fd,parent,name);os.fsync(parent)
        data,st=secure_files.read_at(parent,name,MAX_RECEIPT,private=True,with_stat=True)
        if data!=raw or ident(st)!=inode or st.st_nlink!=1:raise ValueError('Published receipt unconfirmed.')
    finally:os.close(fd)

class Jobs:
    def __init__(self,path):self.store=Store(path)
    def initialize(self):self.store.initialize()
    @contextlib.contextmanager
    def runner(self):
        with secure_files.directory_fd(self.store.path) as parent:
            ds=os.fstat(parent)
            if ds.st_uid!=os.getuid() or ds.st_mode&0o077:raise ValueError('Private job store required.')
            fd=os.open(RUN_LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600,dir_fd=parent)
            try:
                st=os.fstat(fd)
                if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError('Unsafe runner lock.')
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                if ident(st)!=ident(os.stat(RUN_LOCK,dir_fd=parent,follow_symlinks=False)):raise ValueError('Runner lock changed.')
                yield ident(ds),ident(st)
            finally:os.close(fd)
    def check_runner(self,parent,identity):
        if ident(os.fstat(parent))!=identity[0] or ident(os.stat(RUN_LOCK,dir_fd=parent,follow_symlinks=False))!=identity[1]:raise ValueError('Job store or runner lock changed.')
    def records(self,parent,job):
        job=session_id(job);r=optional(parent,job+'.reserved.json');c=optional(parent,job+'.receipt.json')
        if r is None:
            if c is not None:raise ValueError('Receipt without reservation.')
            return None,None
        if set(r)!={'format','job','tool','approval'} or type(r['format']) is not int or r['format']!=1 or r['job']!=job or r['tool'] not in quality.TOOLS or not isinstance(r['approval'],str) or not quality.HASH.fullmatch(r['approval']):raise ValueError('Invalid reservation.')
        if c is not None:
            if set(c)!={'format','job','reservation_sha256','disposition','result','result_sha256'} or type(c['format']) is not int or c['format']!=1 or c['job']!=job or c['reservation_sha256']!=quality.digest(r):raise ValueError('Invalid receipt.')
            if c['disposition']=='unconfirmed':
                if c['result'] is not None or c['result_sha256'] is not None:raise ValueError('Invalid uncertain result.')
            elif c['disposition']=='returned':
                value=c['result']
                if not isinstance(value,dict) or value.get('tool')!=r['tool'] or value.get('approval')!=r['approval'] or type(value.get('status')) is not str or value.get('universal_correctness_certified') is not False or c['result_sha256']!=quality.digest(value):raise ValueError('Invalid adapter result receipt.')
            else:raise ValueError('Invalid disposition.')
        return r,c
    def status(self,job,*,show=False):
        with self.store.lock() as parent:
            r,c=self.records(parent,job)
            if r is None:return {'job':job,'status':'unknown'}
            value={'job':job,'tool':r['tool'],'approval':r['approval'],'status':c['disposition'] if c else 'reserved_or_interrupted','adapter_status':c['result']['status'] if c and c['result'] is not None else None,'result_sha256':c['result_sha256'] if c else None,'automatic_retry':False,'model_disclosure':False}
            if show:value['result']=c['result'] if c else None
            return value
    def start(self,job,request,approval,*,confirm=False):
        job=session_id(job)
        raw=quality.canonical(request)
        if len(raw)>150000:raise ValueError('Request too large.')
        request=model_profiles.parse_arguments(raw.decode('utf-8'))
        p=quality.preview(request)
        if confirm is not True or not isinstance(approval,str) or not hmac.compare_digest(approval,p['approval']):raise ValueError('Exact reviewed request and confirmation required.')
        r={'format':1,'job':job,'tool':p['tool'],'approval':approval}
        with self.runner() as identity:
            with self.store.lock() as parent:
                self.check_runner(parent,identity);existing,c=self.records(parent,job)
                if existing is not None:
                    if existing!=r:raise ValueError('Job ID already reserved for another request.')
                    return {'job':job,'status':'duplicate_no_execution','receipt_status':c['disposition'] if c else 'reserved_or_interrupted'},3
                with os.scandir(parent) as entries:
                    count=0;reserved=0
                    for e in entries:
                        count+=1;reserved+=e.name.endswith('.reserved.json')
                        if count>2*MAX_JOBS+2:raise ValueError('Job store entry bound exceeded.')
                if reserved>=MAX_JOBS:raise ValueError('Job store full.')
                publish(parent,job+'.reserved.json',r)
                if self.records(parent,job)!=(r,None):raise ValueError('Reservation publication unconfirmed.')
            # Never repeat a reserved operation, even after interruption. Only fixed
            # quality.run is reachable; adapter still owns sandbox and time limits.
            with self.store.lock() as parent:
                self.check_runner(parent,identity)
                if self.records(parent,job)!=(r,None):raise ValueError('Reservation changed before dispatch.')
            receipt={'format':1,'job':job,'reservation_sha256':quality.digest(r),'disposition':'unconfirmed','result':None,'result_sha256':None}
            try:
                result=quality.run(request,approval,confirm=True)
                if result.get('tool')!=r['tool'] or result.get('approval')!=approval or type(result.get('status')) is not str or result.get('universal_correctness_certified') is not False:raise ValueError('Invalid adapter result.')
                candidate=receipt|{'disposition':'returned','result':result,'result_sha256':quality.digest(result)}
                encode(candidate);receipt=candidate
            except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,AttributeError,OverflowError,RecursionError):pass
            with self.store.lock() as parent:
                self.check_runner(parent,identity)
                if self.records(parent,job)!=(r,None):raise ValueError('Reservation changed; do not retry.')
                publish(parent,job+'.receipt.json',receipt)
                if self.records(parent,job)!=(r,receipt):raise ValueError('Job receipt unconfirmed; do not retry.')
            result=self.status(job)
            return result,0 if result['adapter_status'] in quality.PASS else 3

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--store',required=True);sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('init');a=sub.add_parser('start');a.add_argument('--id',required=True);a.add_argument('--approve',required=True);a.add_argument('--confirm-execution',action='store_true');a=sub.add_parser('status');a.add_argument('--id',required=True);a=sub.add_parser('result');a.add_argument('--id',required=True);a.add_argument('--confirm-read',action='store_true')
    a=p.parse_args();jobs=Jobs(a.store)
    try:
        if a.command=='init':jobs.initialize();r={'status':'initialized','execution_performed':False};rc=0
        elif a.command=='start':r,rc=jobs.start(a.id,model_profiles.parse_arguments(bounded_input(150000)),a.approve,confirm=a.confirm_execution)
        elif a.command=='result' and not a.confirm_read:raise ValueError('Explicit result read required.')
        else:r=jobs.status(a.id,show=a.command=='result');rc=0
        print(json.dumps(r,ensure_ascii=True));return rc
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print('Quality job refused or unconfirmed; do not retry a reserved job.',file=sys.stderr);return 2
