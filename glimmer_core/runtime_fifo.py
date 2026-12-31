"""Private, explicitly shared, cooperative FIFO for local runtime launches."""
import contextlib,fcntl,json,os,pathlib,re,stat,time,uuid
from . import secure_files

MAX_STATE=65536
MAX_WAITERS=128
LOCK=".fifo.lock"
STATE="fifo.json"

def identity(st):
    return [st.st_dev,st.st_ino]

def scope():
    boot=pathlib.Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    if not re.fullmatch(r"[a-f0-9-]{36}",boot):raise ValueError("Invalid Linux boot identity.")
    return {"boot":boot,"namespace":identity(os.stat("/proc/self/ns/pid")),"uid":os.getuid()}

def process_start(pid):
    if type(pid) is not int or pid<2:raise ValueError("Invalid process identity.")
    try:text=pathlib.Path("/proc",str(pid),"stat").read_text()
    except (FileNotFoundError,ProcessLookupError):return None
    try:cols=text.rsplit(") ",1)[1].split()
    except IndexError:raise ValueError("Invalid process identity record.")
    if len(cols)<20 or not cols[19].isdigit():raise ValueError("Invalid process identity record.")
    return None if cols[0] in ("Z","X") else cols[19]

def private_file(st):
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_nlink!=1:
        raise ValueError("Private regular queue file required.")

def validate(data,expected):
    if not isinstance(data,dict) or set(data)!={"version","scope","lock","directory","next","jobs"}:
        raise ValueError("Invalid queue state.")
    if data["version"]!=1 or type(data["version"]) is not int or any(data[k]!=expected[k] for k in ("scope","lock","directory")):
        raise ValueError("Queue scope differs; no automatic recovery.")
    n=data["next"];jobs=data["jobs"]
    if type(n) is not int or not 1<=n<=2**63-1 or not isinstance(jobs,list) or len(jobs)>MAX_WAITERS:
        raise ValueError("Invalid queue size or sequence.")
    last=0;active=0;owners=set()
    for j in jobs:
        if not isinstance(j,dict) or set(j)!={"ticket","pid","start","state"}:raise ValueError("Invalid queue job.")
        t=j["ticket"];p=j["pid"];start=j["start"]
        if type(t) is not int or not last<t<n or type(p) is not int or not 2<=p<2**31 or not isinstance(start,str) or not re.fullmatch(r"[0-9]{1,24}",start) or j["state"] not in ("waiting","active"):
            raise ValueError("Invalid queue job.")
        if (p,start) in owners:raise ValueError("Duplicate queue owner.")
        owners.add((p,start));last=t
        if j["state"]=="active":
            active+=1
            if active!=1 or j is not jobs[0]:raise ValueError("Invalid active ticket.")
    return data

def prune_waiters(data):
    # A missing ACTIVE owner never implies that its engine child stopped.
    data["jobs"]=[j for j in data["jobs"] if j["state"]=="active" or process_start(j["pid"])==j["start"]]

class Ticket:
    def __init__(self,number):self.number=number;self.retained=False
    def retain(self):self.retained=True

class Queue:
    def __init__(self,path):
        self.path=pathlib.Path(path).expanduser().absolute()
        self.owner={"pid":os.getpid(),"start":process_start(os.getpid())}
        if self.owner["start"] is None:raise RuntimeError("Cannot establish process identity.")
        self.fd=None
    def __enter__(self):
        self.directory=secure_files.directory_fd(self.path);self.fd=self.directory.__enter__()
        try:
            st=os.fstat(self.fd)
            if st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError("Private owner-only queue directory required.")
            return self
        except BaseException:
            self.directory.__exit__(None,None,None);self.fd=None;raise
    def __exit__(self,*args):
        self.directory.__exit__(*args);self.fd=None
    def check_directory(self):
        with secure_files.directory_fd(self.path) as current:
            if identity(os.fstat(current))!=identity(os.fstat(self.fd)):
                raise ValueError("Queue directory replaced.")
    def save(self,data):
        raw=(json.dumps(data,sort_keys=True,separators=(",",":"))+"\n").encode()
        if len(raw)>MAX_STATE:raise ValueError("Queue exceeds size limit.")
        tmp=".fifo-"+uuid.uuid4().hex+".tmp"
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=self.fd)
        try:
            with os.fdopen(fd,"wb") as out:out.write(raw);out.flush();os.fsync(out.fileno())
            os.replace(tmp,STATE,src_dir_fd=self.fd,dst_dir_fd=self.fd);os.fsync(self.fd)
            if secure_files.read_at(self.fd,STATE,MAX_STATE,private=True)!=raw:raise ValueError("Queue write not verified.")
        finally:
            try:os.unlink(tmp,dir_fd=self.fd)
            except FileNotFoundError:pass
    @contextlib.contextmanager
    def transaction(self,*,initialize=True):
        self.check_directory()
        flags=os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK
        created=False
        if initialize:
            try:fd=os.open(LOCK,flags|os.O_CREAT|os.O_EXCL,0o600,dir_fd=self.fd);created=True
            except FileExistsError:fd=os.open(LOCK,flags,dir_fd=self.fd)
        else:fd=os.open(LOCK,flags,dir_fd=self.fd)
        try:
            private_file(os.fstat(fd))
            limit=time.monotonic()+2
            while True:
                try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);break
                except BlockingIOError:
                    if time.monotonic()>=limit:raise RuntimeError("Queue transaction lock busy.")
                    time.sleep(.025)
            current=os.stat(LOCK,dir_fd=self.fd,follow_symlinks=False)
            if identity(current)!=identity(os.fstat(fd)):raise ValueError("Queue lock replaced.")
            expected={"scope":scope(),"lock":identity(current),"directory":identity(os.fstat(self.fd))}
            if created:
                try:os.stat(STATE,dir_fd=self.fd,follow_symlinks=False)
                except FileNotFoundError:
                    data={"version":1,**expected,"next":1,"jobs":[]};self.save(data)
                else:raise ValueError("Queue lock recreated while state exists.")
            else:
                raw,st=secure_files.read_at(self.fd,STATE,MAX_STATE,private=True,with_stat=True);private_file(st)
                data=validate(model_json(raw),expected)
            original=json.dumps(data,sort_keys=True)
            yield data
            self.check_directory()
            if identity(os.stat(LOCK,dir_fd=self.fd,follow_symlinks=False))!=identity(os.fstat(fd)):
                raise ValueError("Queue lock changed during transaction.")
            if json.dumps(data,sort_keys=True)!=original:self.save(validate(data,expected))
        finally:os.close(fd)
    def enqueue(self):
        with self.transaction() as data:
            prune_waiters(data)
            if len(data["jobs"])>=MAX_WAITERS or data["next"]>=2**63-1:raise RuntimeError("Queue full.")
            if any(j["pid"]==self.owner["pid"] and j["start"]==self.owner["start"] for j in data["jobs"]):raise RuntimeError("Process already holds a ticket.")
            n=data["next"];data["next"]+=1
            data["jobs"].append({"ticket":n,**self.owner,"state":"waiting"})
            return n
    def admission(self,n):
        with self.transaction() as data:
            prune_waiters(data)
            if not any(j["ticket"]==n and all(j[k]==v for k,v in self.owner.items()) for j in data["jobs"]):
                raise ValueError("Missing or foreign ticket.")
            head=data["jobs"][0]
            if head["ticket"]==n and head["state"]=="waiting":
                head["state"]="active";return True
            return False
    def finish(self,n,active):
        with self.transaction() as data:
            job=next((j for j in data["jobs"] if j["ticket"]==n),None)
            if job is None or any(job[k]!=v for k,v in self.owner.items()) or job["state"]!=("active" if active else "waiting"):
                raise ValueError("Cannot release missing or foreign queue ticket.")
            data["jobs"].remove(job)
    def status(self):
        with self.transaction(initialize=False) as data:
            return {"next":data["next"],"jobs":[{"ticket":j["ticket"],"state":j["state"],"owner_alive":process_start(j["pid"])==j["start"]} for j in data["jobs"]]}
    @contextlib.contextmanager
    def lease(self,wait_seconds,should_stop=lambda:False):
        if type(wait_seconds) is not int or not 1<=wait_seconds<=3600:raise ValueError("Queue wait must be 1–3600 seconds.")
        end=time.monotonic()+wait_seconds
        n=self.enqueue();active=False;ticket=Ticket(n)
        try:
            while not should_stop() and time.monotonic()<end:
                if self.admission(n):active=True;break
                time.sleep(min(.2,max(0,end-time.monotonic())))
            if not active:raise RuntimeError("Queue wait cancelled or expired.")
            yield ticket
        finally:
            if not ticket.retained:self.finish(n,active)

def model_json(raw):
    def pairs(xs):
        result={}
        for k,v in xs:
            if k in result:raise ValueError("Duplicate queue state key.")
            result[k]=v
        return result
    return json.loads(raw,object_pairs_hook=pairs)

@contextlib.contextmanager
def lease(path,wait_seconds,should_stop):
    with Queue(path) as q:
        with q.lease(wait_seconds,should_stop) as t:yield t
