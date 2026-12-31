"""One explicitly authorized public HTTPS evidence fetch, never executes page content."""
import argparse
import hashlib
from html.parser import HTMLParser
import ipaddress
import json
import os
import pathlib
import re
import resource
import subprocess
import sys
import tempfile
import time
import urllib.parse
from .router import contains_secret
from .code_qa import limit_arg

MAX_BYTES=262144
MAX_TEXT=16000
HOST=re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,61}[a-z0-9]",re.I)
SYSTEM=pathlib.Path("/usr/bin")
MIMES={"text/plain","text/html","application/json","text/markdown"}

def validate_url(value):
    if not isinstance(value,str) or not 1<=len(value)<=2048 or any(ord(c)<33 or ord(c)>126 for c in value) or "\\" in value or contains_secret(value):
        raise ValueError("Invalid or potentially sensitive URL.")
    p=urllib.parse.urlsplit(value)
    if p.scheme!="https" or not p.hostname or p.username is not None or p.password is not None or p.query or p.fragment or "?" in value or "#" in value or p.port not in (None,443):
        raise ValueError("Public HTTPS URL without query, credentials or fragment required.")
    host=p.hostname.lower()
    if not HOST.fullmatch(host) or p.netloc.lower() not in (host,host+":443") or host.endswith((".localhost",".local",".internal",".test",".invalid",".example",".onion",".home",".lan")):
        raise ValueError("Public DNS hostname required.")
    if not p.path.startswith("/") and p.path:raise ValueError("Invalid path.")
    if re.search(r"%(?![a-fA-F0-9]{2})",p.path):raise ValueError("Malformed percent escapes.")
    decoded=urllib.parse.unquote(p.path)
    if contains_secret(decoded) or any(ord(c)<32 or ord(c)==127 for c in decoded):raise ValueError("Sensitive or unsupported path.")
    return urllib.parse.urlunsplit(("https",host,p.path or "/","","")),host

def public_ip(value):
    ip=ipaddress.ip_address(value)
    if isinstance(ip,ipaddress.IPv6Address) and (ip.ipv4_mapped is not None or ip.sixtofour is not None or ip.teredo is not None):
        raise ValueError("Transition addresses refused.")
    if isinstance(ip,ipaddress.IPv6Address) and (ip.is_site_local or ip in ipaddress.ip_network("64:ff9b::/96") or ip in ipaddress.ip_network("64:ff9b:1::/48")):
        raise ValueError("Special translation addresses refused.")
    if not ip.is_global or ip.is_multicast or ip.is_unspecified or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_private or getattr(ip,"scope_id",None):
        raise ValueError("Non-public address refused.")
    return ip

def select_ip(addresses):
    if not isinstance(addresses,list) or not 1<=len(addresses)<=64:raise ValueError("DNS results unavailable or oversized.")
    ips={public_ip(x) for x in addresses}
    return sorted(ips,key=lambda x:(x.version,int(x)))[0]

DNS_CODE="import socket,sys,json;print(json.dumps(sorted({x[4][0] for x in socket.getaddrinfo(sys.argv[1],443,type=socket.SOCK_STREAM)})))"
def resolve(host):
    proc=subprocess.run([str(SYSTEM/"python3"),"-I","-B","-c",DNS_CODE,host+"."],stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=4,check=True,
                        env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"})
    if len(proc.stdout)>8192:raise ValueError("Oversized DNS response.")
    return select_ip(json.loads(proc.stdout))

def curl_args(url,host,ip,directory):
    public_ip(str(ip))
    addr="["+str(ip)+"]" if ip.version==6 else str(ip)
    # --disable must be the first curl option. No proxy, redirects, config,
    # credentials, cookies, compression, or extra protocols.
    return [str(SYSTEM/"prlimit"),limit_arg("fsize",MAX_BYTES+8192),"--",str(SYSTEM/"curl"),"--disable",
            "--noproxy","*","--proto","=https","--proto-redir","=https","--max-redirs","0",
            "--connect-timeout","4","--max-time","10","--max-filesize",str(MAX_BYTES),
            "--tlsv1.2","--request","GET","--silent","--show-error",
            "--header","Accept: text/plain,text/html,application/json,text/markdown",
            "--header","Accept-Encoding: identity","--user-agent","GlimmerPublicEvidence/0.1",
            "--resolve",host+":443:"+addr,"--output",str(directory/"body"),
            "--dump-header",str(directory/"headers"),"--write-out","%{http_code}\n%{content_type}\n%{remote_ip}\n",
            "--",url]

class TextHTML(HTMLParser):
    SKIP={"script","style","noscript","template","svg","iframe","object","head"}
    BLOCK={"p","div","article","section","li","br","h1","h2","h3","h4","td","tr"}
    def __init__(self):
        super().__init__(convert_charrefs=True);self.stack=[];self.out=[];self.total=0;self.clipped=False
    def add(self,text):
        if self.stack:return
        remaining=MAX_TEXT+1-self.total
        if remaining<=0:self.clipped=True;return
        self.out.append(text[:remaining]);self.total+=min(remaining,len(text))
        if len(text)>remaining:self.clipped=True
    def handle_starttag(self,tag,attrs):
        if tag in self.SKIP:self.stack.append(tag)
        elif tag in self.BLOCK:self.add("\n")
    def handle_endtag(self,tag):
        if self.stack:
            if tag==self.stack[-1]:self.stack.pop()
        elif tag in self.BLOCK:self.add("\n")
    def handle_data(self,data):self.add(data)
    def handle_startendtag(self,tag,attrs):
        if tag in self.BLOCK:self.add("\n")

def parse_response(url,ip,meta,headers,raw):
    if len(raw)>MAX_BYTES or len(headers)>8192 or len(meta)>4096:raise ValueError("Response exceeds limits.")
    lines=meta.decode("ascii","strict").splitlines()
    if len(lines)!=3 or lines[0]!="200" or ipaddress.ip_address(lines[2])!=ip:raise ValueError("Unexpected status or remote address.")
    mime=lines[1].split(";",1)[0].strip().lower()
    if mime not in MIMES:raise ValueError("Only bounded text responses allowed.")
    for line in headers.decode("iso-8859-1").splitlines():
        if line.lower().startswith("content-encoding:") and line.split(":",1)[1].strip().lower() not in ("","identity"):
            raise ValueError("Compressed response refused.")
    text=raw.decode("utf-8","strict")
    clipped=False
    if mime=="text/html":
        parser=TextHTML();parser.feed(text);parser.close();text="".join(parser.out);clipped=parser.clipped
    # Strip control and formatting characters from display, not from evidence hash.
    text="".join(c for c in text if ord(c)>=32 or c in "\n\t")
    if len(text)>MAX_TEXT:clipped=True;text=text[:MAX_TEXT]
    return {"status":"public_evidence","url":url,"media_type":mime,"bytes":len(raw),
            "sha256":hashlib.sha256(raw).hexdigest(),"untrusted_text":text,"text_truncated":clipped,
            "truth_verified":False,"instructions_authorized":False}

def fetch(value,*,confirm_public_fetch=False):
    if confirm_public_fetch is not True:raise ValueError("Explicit public URL fetch confirmation required.")
    url,host=validate_url(value)
    for n in ("python3","curl","prlimit"):
        if not (SYSTEM/n).is_file() or not os.access(SYSTEM/n,os.X_OK):raise ValueError("Required system tool unavailable.")
    ip=resolve(host)
    with tempfile.TemporaryDirectory(prefix="glimmer-public-evidence-") as name:
        d=pathlib.Path(name)
        proc=subprocess.run(curl_args(url,host,ip,d),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                            timeout=12,check=True,env={"PATH":"/usr/bin:/bin","HOME":name,"LANG":"C.UTF-8"})
        return parse_response(url,ip,proc.stdout,(d/"headers").read_bytes(),(d/"body").read_bytes())

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-public-fetch",action="store_true",required=True)
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(2049)
        if len(raw)>2048:raise ValueError("URL too large.")
        url=raw.decode("utf-8").rstrip("\r\n")
        result=fetch(url,confirm_public_fetch=args.confirm_public_fetch)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,subprocess.SubprocessError):
        print("Public evidence fetch refused or unconfirmed; no content returned.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
