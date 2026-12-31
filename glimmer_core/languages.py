"""Portable original language guides; local opt-in registry, no execution."""
import hashlib
import json
import pathlib
import re
import urllib.parse
from . import secure_files
from .session_store import Store
from .model_profiles import parse_arguments

GUIDE_FILE=pathlib.Path(__file__).absolute().with_name("language_guides.json")
REGISTRY_FILE="languages.json"
LIMIT=128*1024
ID=re.compile(r"[a-z][a-z0-9-]{0,39}\Z")
HASH=re.compile(r"[a-f0-9]{64}\Z")
KINDS={"installed-guide","experimental-guide","reference-only"}


def canonical(value):
    raw=json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
    if len(raw)>LIMIT:raise ValueError("Guide data exceeds limit.")
    return raw


def digest(value):return hashlib.sha256(canonical(value)).hexdigest()


def exact(value,fields):
    if not isinstance(value,dict) or set(value)!=set(fields.split()):raise ValueError("Invalid guide fields.")


def ident(value):
    if not isinstance(value,str) or not ID.fullmatch(value):raise ValueError("Unknown language ID.")
    return value


def text(value,max_chars):
    if not isinstance(value,str) or not 1<=len(value)<=max_chars or not value.strip() or any(ord(c)<32 and c not in "\n\t" for c in value):
        raise ValueError("Invalid guide text.")
    value.encode("utf-8")
    return value


def validate_guide(g):
    exact(g,"id name kind reference_version guide exercise sources provenance")
    ident(g["id"]);text(g["name"],100);text(g["reference_version"],120)
    if g["kind"] not in KINDS:raise ValueError("Unsupported guide kind.")
    text(g["guide"],6000);text(g["exercise"],2000)
    urls=g["sources"]
    if not isinstance(urls,list) or not 1<=len(urls)<=12 or len(set(urls))!=len(urls):raise ValueError("Invalid reference list.")
    for url in urls:
        u=urllib.parse.urlsplit(text(url,500))
        if u.scheme!="https" or not u.hostname or u.username or u.password or u.query or u.fragment:
            raise ValueError("References must be public HTTPS pointers without credentials.")
    basis=g["provenance"]
    if not isinstance(basis,list) or not 1<=len(basis)<=8:raise ValueError("Invalid source provenance.")
    for item in basis:
        exact(item,"source sha256 section")
        # Only generic source filenames; never disclose installation paths.
        if not isinstance(item["source"],str) or not re.fullmatch(r"[a-z0-9.-]{1,80}\.(?:tsv|json)",item["source"]):
            raise ValueError("Invalid source name.")
        if not isinstance(item["sha256"],str) or not HASH.fullmatch(item["sha256"]):raise ValueError("Invalid source digest.")
        text(item["section"],120)
    return g


def validate_bundle(bundle):
    exact(bundle,"format guides")
    if type(bundle["format"]) is not int or bundle["format"]!=1 or not isinstance(bundle["guides"],list) or not 1<=len(bundle["guides"])<=64:
        raise ValueError("Invalid bundle.")
    out={}
    for guide in bundle["guides"]:
        validate_guide(guide)
        if guide["id"] in out:raise ValueError("Duplicate guide ID.")
        out[guide["id"]]=guide
    return out


def load_bundle():
    # Fixed installed package data only: never load user-supplied executable,
    # arbitrary catalogue, runtime, URL or model output.
    raw=secure_files.read(GUIDE_FILE,LIMIT)
    return validate_bundle(parse_arguments(raw.decode("utf-8")))


def catalog():
    return [{"id":g["id"],"name":g["name"],"kind":g["kind"],"reference_version":g["reference_version"]}
            for g in load_bundle().values()]


def validate_registry(m):
    exact(m,"format enabled")
    if type(m["format"]) is not int or m["format"]!=1 or not isinstance(m["enabled"],dict) or len(m["enabled"])>64:
        raise ValueError("Invalid registry.")
    for k,v in m["enabled"].items():
        ident(k)
        if not isinstance(v,str) or not HASH.fullmatch(v):raise ValueError("Invalid guide digest.")
    return m


class Registry:
    def __init__(self,path):self.base=Store(path)
    def initialize(self):
        self.base.initialize()
        with self.base.lock():
            secure_files.write_new(self.base.path/REGISTRY_FILE,canonical({"format":1,"enabled":{}}))
    def read_at(self,parent):
        raw,st=secure_files.read_at(parent,REGISTRY_FILE,LIMIT,private=True,with_stat=True)
        if st.st_nlink!=1:raise ValueError("Hardlinked registry refused.")
        return validate_registry(parse_arguments(raw.decode("utf-8"))),raw
    def status(self):
        with self.base.lock() as parent:return self.read_at(parent)[0]
    def enable(self,guide_id):
        guide=load_bundle().get(ident(guide_id))
        if guide is None:raise ValueError("Unknown bundled guide.")
        h=digest(guide)
        with self.base.lock() as parent:
            m,old=self.read_at(parent)
            if guide_id in m["enabled"]:
                if m["enabled"][guide_id]!=h:raise ValueError("Guide changed; disable and explicitly enable again.")
                return {"id":guide_id,"sha256":h,"already_enabled":True}
            m["enabled"][guide_id]=h
            secure_files.replace(self.base.path/REGISTRY_FILE,old,canonical(validate_registry(m)))
        return {"id":guide_id,"sha256":h,"already_enabled":False}
    def disable(self,guide_id):
        ident(guide_id)
        with self.base.lock() as parent:
            m,old=self.read_at(parent)
            if guide_id not in m["enabled"]:raise ValueError("Guide not enabled.")
            del m["enabled"][guide_id]
            secure_files.replace(self.base.path/REGISTRY_FILE,old,canonical(validate_registry(m)))
    def show(self,guide_id):
        guide=load_bundle().get(ident(guide_id))
        if guide is None:raise ValueError("Unknown bundled guide.")
        with self.base.lock() as parent:
            m,_=self.read_at(parent)
            h=digest(guide)
            if m["enabled"].get(guide_id)!=h:raise ValueError("Guide not explicitly enabled or changed.")
            return {"guide":guide,"sha256":h,
                    "note":"Reference only; not evidence of model mastery or installed compiler. No external documentation or compiler is distributed."}
