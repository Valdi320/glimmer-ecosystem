"""Acquire one explicitly reviewed public artifact by exact size and SHA-256; never execute it."""
import argparse,hashlib,hmac,ipaddress,json,os,pathlib,re,stat,subprocess,sys,tempfile,uuid
from . import web_evidence as web,secure_files,installer,project_capabilities as caps,model_profiles
from .code_qa import limit_arg
from .cli import bounded_input

MAX_BYTES=64*1024*1024
HASH=re.compile(r"[a-f0-9]{64}")
NAME=re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}")

def normalize(data):
    caps.exact(data,"url sha256 bytes name")
    url,host=web.validate_url(data["url"])
    if not isinstance(data["sha256"],str) or not HASH.fullmatch(data["sha256"]):raise ValueError("Independent SHA-256 required.")
    if type(data["bytes"]) is not int or not 1<=data["bytes"]<=MAX_BYTES:raise ValueError("Exact bounded size required.")
    name=data["name"]
    if not isinstance(name,str) or not NAME.fullmatch(name) or not caps.safe_name(name) or ".." in name:
        raise ValueError("Explicit safe artifact name required.")
    return {"url":url,"host":host,"sha256":data["sha256"],"bytes":data["bytes"],"name":name}

def parent_info(parent):
    st=os.fstat(parent)
    if st.st_uid!=os.getuid() or st.st_mode&0o022:raise ValueError("Dedicated owner-controlled destination required.")
    return [st.st_dev,st.st_ino]

def absent(parent,name):
    try:os.stat(name,dir_fd=parent,follow_symlinks=False)
    except FileNotFoundError:return
    raise FileExistsError("Artifact destination already exists.")

def preview(data,destination):
    req=normalize(data);p=caps.root_path(destination)
    with secure_files.directory_fd(p) as parent:
        identity=parent_info(parent);absent(parent,req["name"])
    bound={"request":req,"destination":str(p),"destination_identity":identity}
    return {"status":"review_ready","request":req,"destination":str(p),"destination_identity":identity,
            "approval":hashlib.sha256(caps.canonical(bound)).hexdigest(),"network_performed":False,"executed":False}

def curl_args(req,ip,directory):
    ip=web.public_ip(str(ip));addr="["+str(ip)+"]" if ip.version==6 else str(ip)
    return [str(web.SYSTEM/"prlimit"),limit_arg("fsize",max(req["bytes"],8192)),"--",str(web.SYSTEM/"curl"),"--disable",
        "--noproxy","*","--proto","=https","--proto-redir","=https","--max-redirs","0",
        "--connect-timeout","8","--max-time","60","--max-filesize",str(req["bytes"]),
        "--tlsv1.2","--request","GET","--silent","--show-error",
        "--header","Accept: application/octet-stream,*/*","--header","Accept-Encoding: identity",
        "--user-agent","GlimmerVerifiedArtifact/0.1","--resolve",req["host"]+":443:"+addr,
        "--output",str(directory/"body"),"--dump-header",str(directory/"headers"),
        "--write-out","%{http_code}\\n%{remote_ip}\\n","--",req["url"]]

def validate_response(req,ip,meta,headers,raw):
    if len(meta)>1024 or len(headers)>8192:raise ValueError("Response metadata too large.")
    lines=meta.decode("ascii","strict").splitlines()
    if len(lines)!=2 or lines[0]!="200" or ipaddress.ip_address(lines[1])!=ip:raise ValueError("Unexpected status or remote address.")
    for line in headers.decode("iso-8859-1").splitlines():
        if line.lower().startswith("content-encoding:") and line.split(":",1)[1].strip().lower() not in ("","identity"):
            raise ValueError("Compressed transport refused.")
    if not isinstance(raw,bytes) or len(raw)!=req["bytes"] or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(),req["sha256"]):
        raise ValueError("Exact artifact size or SHA-256 mismatch.")
    return raw

def download(req):
    for n in ("python3","curl","prlimit"):
        if not (web.SYSTEM/n).is_file() or not os.access(web.SYSTEM/n,os.X_OK):raise ValueError("Required system tool unavailable.")
    ip=web.resolve(req["host"])
    with tempfile.TemporaryDirectory(prefix="glimmer-verified-artifact-") as directory:
        d=pathlib.Path(directory)
        proc=subprocess.run(curl_args(req,ip,d),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            timeout=65,check=True,env={"PATH":"/usr/bin:/bin","HOME":directory,"LANG":"C.UTF-8"})
        return validate_response(req,ip,proc.stdout,secure_files.read(d/"headers",8192),secure_files.read(d/"body",req["bytes"]))

def publish(parent,destination,name,raw,expected):
    # All writes use the open owner-controlled parent, no executable bit, and
    # renameat2 with no replacement. An existing destination stays intact.
    temp=".glimmer-artifact-"+uuid.uuid4().hex;created=False
    try:
        fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=parent);created=True
        with os.fdopen(fd,"wb") as file:file.write(raw);file.flush();os.fsync(file.fileno())
        checked,st=secure_files.read_at(parent,temp,len(raw),private=True,with_stat=True)
        if checked!=raw or hashlib.sha256(checked).hexdigest()!=expected or st.st_mode&0o111:raise ValueError("Staged artifact verification failed.")
        with secure_files.directory_fd(destination) as current:
            if parent_info(current)!=parent_info(parent):raise ValueError("Destination changed.")
        installer.rename_no_replace(parent,temp,name);created=False;os.fsync(parent)
        actual,st=secure_files.read_at(parent,name,len(raw),private=True,with_stat=True)
        if actual!=raw or st.st_mode&0o111:raise ValueError("Published artifact verification failed.")
        with secure_files.directory_fd(destination) as current:
            if parent_info(current)!=parent_info(parent):raise ValueError("Published destination changed.")
    finally:
        if created:
            try:os.unlink(temp,dir_fd=parent)
            except FileNotFoundError:pass

def acquire(data,destination,approval,*,confirm_public_fetch=False,fetcher=download):
    if confirm_public_fetch is not True:raise ValueError("Explicit reviewed network fetch required.")
    plan=preview(data,destination)
    if not isinstance(approval,str) or not hmac.compare_digest(plan["approval"],approval):raise ValueError("Reviewed request changed.")
    req=plan["request"];p=pathlib.Path(plan["destination"])
    with secure_files.directory_fd(p) as parent:
        if parent_info(parent)!=plan["destination_identity"]:raise ValueError("Destination changed.")
        absent(parent,req["name"])
        raw=fetcher(req)
        if not isinstance(raw,bytes) or len(raw)!=req["bytes"] or hashlib.sha256(raw).hexdigest()!=req["sha256"]:raise ValueError("Artifact size or SHA-256 mismatch.")
        absent(parent,req["name"])
        publish(parent,p,req["name"],raw,req["sha256"])
    return {"status":"acquired","url":req["url"],"sha256":req["sha256"],"bytes":req["bytes"],"name":req["name"],
            "network_performed":True,"executed":False,"extracted":False,"publisher_trust_verified":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("preview","acquire"))
    parser.add_argument("--destination",required=True);parser.add_argument("--approve")
    parser.add_argument("--confirm-public-fetch",action="store_true")
    a=parser.parse_args()
    try:
        data=model_profiles.parse_arguments(bounded_input(5000))
        if a.action=="preview":
            if a.approve or a.confirm_public_fetch:raise ValueError("Preview does not use network.")
            result=preview(data,a.destination)
        else:result=acquire(data,a.destination,a.approve,confirm_public_fetch=a.confirm_public_fetch)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,subprocess.SubprocessError,KeyError,OverflowError,RecursionError):
        print("Artifact acquisition refused or unconfirmed; no execution or overwrite.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
