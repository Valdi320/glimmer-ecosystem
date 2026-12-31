"""Optional read-only structural inspection of explicitly selected self-contained GLB."""
import argparse
import hashlib
import json
import math
import os
import pathlib
import struct
import sys
import tempfile
from . import code_qa,secure_files,router,model_profiles,project_capabilities as caps

MAX_ASSET=8*1024*1024
MAX_PARTS=128

def trusted_bob(value):
    if not isinstance(value,str) or not 1<=len(value)<=4096:raise ValueError("Explicit Bob executable required.")
    p=pathlib.Path(value)
    if not p.is_absolute() or ".." in p.parts or p.name!="bob":raise ValueError("Select the exact trusted Bob binary.")
    with secure_files.directory_fd(p.parent):
        if p.is_symlink() or not p.is_file() or not os.access(p,os.X_OK):raise ValueError("Trusted real Bob binary required.")
    return p

def read_asset(value):
    if not isinstance(value,str) or not 1<=len(value)<=4096:raise ValueError("Select explicit GLB asset.")
    p=pathlib.Path(value)
    if not p.is_absolute() or ".." in p.parts or p.suffix.lower()!=".glb" or not caps.safe_name(p.name):
        raise ValueError("Explicit absolute safe GLB path required.")
    with secure_files.directory_fd(p.parent) as fd:
        raw,st=secure_files.read_at(fd,p.name,MAX_ASSET,with_stat=True)
    if st.st_nlink!=1:raise ValueError("Hardlinked asset refused.")
    return raw,hashlib.sha256(raw).hexdigest()

def validate_glb(raw):
    if not isinstance(raw,bytes) or not 20<=len(raw)<=MAX_ASSET:raise ValueError("Invalid GLB size.")
    magic,version,length=struct.unpack_from("<4sII",raw)
    if magic!=b"glTF" or version!=2 or length!=len(raw):raise ValueError("Invalid GLB header.")
    off=12;chunks=[]
    while off<len(raw):
        if off+8>len(raw):raise ValueError("Truncated GLB chunk.")
        n,kind=struct.unpack_from("<I4s",raw,off);off+=8
        if n%4 or off+n>len(raw):raise ValueError("Invalid GLB chunk length.")
        chunks.append((kind,raw[off:off+n]));off+=n
        if len(chunks)>2:raise ValueError("Unsupported GLB chunks.")
    if not chunks or chunks[0][0]!=b"JSON" or (len(chunks)==2 and chunks[1][0]!=b"BIN\0"):
        raise ValueError("Self-contained GLB JSON/BIN chunks required.")
    text=chunks[0][1].decode("utf-8","strict")
    if router.contains_secret(text):raise ValueError("Potentially sensitive GLB metadata.")
    doc=model_profiles.parse_arguments(text)
    if not isinstance(doc,dict) or not isinstance(doc.get("asset"),dict) or doc["asset"].get("version")!="2.0":
        raise ValueError("Invalid glTF 2.0 metadata.")
    for name in ("buffers","images"):
        rows=doc.get(name,[])
        if not isinstance(rows,list):raise ValueError("Invalid metadata array.")
        for row in rows:
            if not isinstance(row,dict) or "uri" in row:raise ValueError("External or URI-based asset reference refused.")
    return {"glb_version":2,"bytes":len(raw),"chunks":len(chunks)}

def finite(value):
    return type(value) in (int,float) and math.isfinite(value)

def vector(v):
    return isinstance(v,list) and len(v)==3 and all(finite(x) for x in v)

def normalize(raw):
    data=model_profiles.parse_arguments(raw)
    if not isinstance(data,dict) or data.get("ok") is not True or not isinstance(data.get("parts"),dict) or not 1<=len(data["parts"])<=MAX_PARTS:
        raise ValueError("Invalid Bob inspection receipt.")
    parts=[]
    for name,p in data["parts"].items():
        if not isinstance(name,str) or not 1<=len(name)<=160 or router.contains_secret(name) or not name.isprintable() or not isinstance(p,dict):
            raise ValueError("Invalid part name or report.")
        row={"name":name}
        for field in ("faces","verts","tris","components","genus","boundary_edges","non_manifold_edges"):
            value=p.get(field)
            if type(value) is not int or value<0:raise ValueError("Invalid mesh count.")
            row[field]=value
        if type(p.get("watertight")) is not bool:raise ValueError("Missing watertight observation.")
        row["watertight"]=p["watertight"]
        for field in ("volume","surface_area"):
            value=p.get(field)
            if not finite(value) or (field=="surface_area" and value<0):raise ValueError("Invalid measurement.")
            row[field]=value
        for field in ("bbox_min","bbox_max"):
            value=p.get(field)
            if not vector(value):raise ValueError("Invalid bounds.")
            row[field]=value
        if any(a>b for a,b in zip(row["bbox_min"],row["bbox_max"])):raise ValueError("Inverted bounds.")
        if "open_at" in p:
            if not vector(p["open_at"]):raise ValueError("Invalid open edge location.")
            row["open_at"]=p["open_at"]
        parts.append(row)
    return parts

def sandbox_ready(work,binary,runner):
    code_qa.check_dependencies()
    pre=runner(work,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,
                     os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],
               timeout=5,bob=binary,label="bob-preflight")
    if pre["returncode"]!=0 or pre["timeout"] or pre["output_incomplete"] or pre["output"].strip()!="GLIMMER_SANDBOX_OK":
        raise ValueError("Bob sandbox unavailable.")
    version=runner(work,["/opt/bob","version"],timeout=5,bob=binary,label="bob-version")
    if version["returncode"]!=0 or version["timeout"] or version["output_incomplete"] or version["output"].splitlines()[:1]!=["bob 1.4"]:
        raise ValueError("Unsupported Bob version.")

def inspect(value,*,bob,confirm_trusted_runtime=False,runner=code_qa.run_isolated):
    if confirm_trusted_runtime is not True:raise ValueError("Explicit trusted Bob runtime approval required.")
    raw,digest=read_asset(value);metadata=validate_glb(raw);binary=trusted_bob(bob)
    code_qa.check_dependencies()
    with tempfile.TemporaryDirectory(prefix="glimmer-bob-asset-") as directory:
        work=pathlib.Path(directory);p=work/"asset.glb";p.write_bytes(raw);p.chmod(0o600)
        sandbox_ready(work,binary,runner)
        phase=runner(work,["/opt/bob","inspect","--json","/work/asset.glb"],timeout=10,bob=binary,label="bob-inspect")
        if phase["returncode"]!=0 or phase["timeout"] or phase["output_incomplete"]:raise ValueError("Incomplete Bob inspection.")
        parts=normalize(phase["output"])
        with secure_files.directory_fd(work) as fd:
            if secure_files.read_at(fd,"asset.glb",MAX_ASSET)!=raw:raise ValueError("Temporary asset changed.")
    _,after=read_asset(value)
    if after!=digest:raise ValueError("Source asset changed during inspection.")
    return {"status":"observed_mesh_metrics","asset_sha256":digest,"asset":metadata,"bob_version":"1.4","parts":parts,
            "visual_quality_certified":False,"physical_simulation_verified":False,"all_openings_are_defects":False,
            "production_actions_executed":False,"sandbox_preflight":True,"network_enabled":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset",required=True)
    parser.add_argument("--bob",required=True)
    parser.add_argument("--confirm-trusted-runtime",action="store_true",required=True)
    args=parser.parse_args()
    try:
        result=inspect(args.asset,bob=args.bob,confirm_trusted_runtime=args.confirm_trusted_runtime)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print("Bob inspection refused or incomplete; source asset unchanged by this command.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
