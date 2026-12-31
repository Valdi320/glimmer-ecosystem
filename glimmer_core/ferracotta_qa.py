"""Generate and inspect a bounded Ferracotta 0.2.0 creature candidate."""
import argparse,hashlib,json,os,pathlib,re,struct,sys,tempfile
from . import bob_asset,bob_build,code_qa,secure_files,session_transfer,model_profiles

STARTERS=("pip","kilnivore","biped","quadruped","serpent","glider","ripple","bramble","ochre","forest","nova","riptide","caldera")
FORMS=("baby","adult_female","adult_male","pregnant","elder")
def specification(value):
    if not isinstance(value,dict) or not set(value)<={"starter","form","iris_rgb"}:raise ValueError("Invalid creature request.")
    s={"starter":"pip","form":"adult_male",**value}
    if s["starter"] not in STARTERS or s["form"] not in FORMS:raise ValueError("Invalid preset.")
    if "iris_rgb" in s:
        x=s["iris_rgb"]
        if not isinstance(x,list) or len(x)!=3 or any(type(i) is not int or not 0<=i<=255 for i in x):raise ValueError("Invalid iris RGB.")
    return s

def trusted(value):
    if not isinstance(value,str) or not 1<=len(value)<=4096:raise ValueError("Explicit Ferracotta binary required.")
    p=pathlib.Path(value)
    if not p.is_absolute() or ".." in p.parts or p.name!="ferracotta":raise ValueError("Select exact Ferracotta binary.")
    with secure_files.directory_fd(p.parent):
        if p.is_symlink() or not p.is_file() or not os.access(p,os.X_OK):raise ValueError("Trusted real Ferracotta binary required.")
    return p

def receipt(output,spec,dry):
    d=model_profiles.parse_arguments(output)
    if not isinstance(d,dict) or d.get("schema")!=1 or d.get("ok") is not True or d.get("dry_run") is not dry or d.get("form")!=spec["form"]:raise ValueError("Invalid Ferracotta result.")
    digest=d.get("digest")
    a=d.get("attachments")
    if not isinstance(digest,str) or not re.fullmatch(r"[a-f0-9]{64}",digest) or not isinstance(a,list) or len(a)>128:raise ValueError("Invalid creature receipt.")
    ids=[]
    for row in a:
        if not isinstance(row,dict) or type(row.get("id")) is not int or row["id"]<=0:raise ValueError("Invalid attachment.")
        ids.append(row["id"])
    if len(set(ids))!=len(ids):raise ValueError("Duplicate attachment.")
    coat=d.get("coat")
    iris=coat.get("iris_rgb") if isinstance(coat,dict) else None
    if not isinstance(iris,list) or len(iris)!=3 or any(type(i) is not int or not 0<=i<=255 for i in iris):raise ValueError("Invalid observed iris color.")
    return {"family_digest":digest,"attachment_count":len(ids),"iris_rgb":iris}

def animation_metadata(raw):
    bob_asset.validate_glb(raw)
    n=struct.unpack_from("<I",raw,12)[0];doc=model_profiles.parse_arguments(raw[20:20+n].decode("utf-8"))
    skins=doc.get("skins",[]);animations=doc.get("animations",[])
    if not isinstance(skins,list) or not isinstance(animations,list):raise ValueError("Invalid rig metadata.")
    if len(skins)>64 or len(animations)>128:raise ValueError("Too many declared rig objects.")
    return {"declared_skins":len(skins),"declared_animation_clips":len(animations)}

def generate(value,*,ferracotta,bob,candidate,confirm_trusted_runtime=False,confirm_create_candidate=False,runner=code_qa.run_isolated):
    if confirm_trusted_runtime is not True or confirm_create_candidate is not True:raise ValueError("Explicit runtime and creation approval required.")
    spec=specification(value);binary=trusted(ferracotta);bob_asset.trusted_bob(bob);p=bob_build.asset_path(candidate)
    code_qa.check_dependencies()
    with secure_files.directory_fd(p.parent) as parent:
        identity=session_transfer.destination_identity(parent)
        secure_files.patch_require_absent(parent,p.name)
        with tempfile.TemporaryDirectory(prefix="glimmer-ferracotta-") as directory:
            w=pathlib.Path(directory)
            def phase(args,timeout,write=False):
                r=runner(w,args,timeout=timeout,writable=write,ferracotta=binary,label="ferracotta-phase")
                if r["returncode"]!=0 or r["timeout"] or r["output_incomplete"]:raise ValueError("Incomplete Ferracotta phase.")
                return r["output"]
            if phase(["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],5).strip()!="GLIMMER_SANDBOX_OK":raise ValueError("Sandbox unavailable.")
            if phase(["/opt/ferracotta","--version"],5).strip()!="0.2.0":raise ValueError("Unsupported Ferracotta version.")
            base=["/opt/ferracotta","--library","/tmp/library","--starter",spec["starter"]]
            before=receipt(phase(base+["--form",spec["form"],"--inspect"],5),spec,False)
            expected=before;edit=None;args=["--form",spec["form"]]
            if "iris_rgb" in spec:
                edit=json.dumps({"version":1,"form":spec["form"],"operations":[{"op":"coat","iris":spec["iris_rgb"]}]},separators=(",",":")).encode()
                path=w/"edit.fedit";path.write_bytes(edit);path.chmod(0o600)
                args=["--apply","/work/edit.fedit"]
                expected=receipt(phase(base+args+["--dry-run"],5),spec,True)
                if expected["iris_rgb"]!=spec["iris_rgb"] or expected["attachment_count"]!=before["attachment_count"]:raise ValueError("Iris request not observed or attachment count changed.")
            actual=receipt(phase(base+args+["--export","/work/candidate.glb"],20,True),spec,False)
            if actual!=expected:raise ValueError("Preview and export differ.")
            with secure_files.directory_fd(w) as fd:
                raw,st=secure_files.read_at(fd,"candidate.glb",bob_asset.MAX_ASSET,with_stat=True)
                if st.st_nlink!=1 or (edit is not None and secure_files.read_at(fd,"edit.fedit",4096)!=edit):raise ValueError("Unexpected output alteration.")
            rig=animation_metadata(raw)
            inspection=bob_asset.inspect(str(w/"candidate.glb"),bob=bob,confirm_trusted_runtime=True,runner=runner)
            digest=hashlib.sha256(raw).hexdigest()
            if inspection["asset_sha256"]!=digest:raise ValueError("GLB inspection mismatch.")
        bob_build.save_at(parent,p,identity,raw)
    return {"status":"creature_candidate_created","spec":spec,"before":before,"preview_and_export":actual,"candidate":str(p),"candidate_sha256":digest,"rig_metadata":rig,"mesh_inspection":inspection,"visual_quality_certified":False,"motion_verified":False,"production_assets_replaced":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ("ferracotta","bob","candidate"):parser.add_argument("--"+k,required=True)
    for k in ("confirm-trusted-runtime","confirm-create-candidate"):parser.add_argument("--"+k,action="store_true",required=True)
    a=parser.parse_args()
    try:
        spec=model_profiles.parse_arguments(sys.stdin.buffer.read(8193).decode("utf-8"))
        print(json.dumps(generate(spec,**vars(a)),ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print("Ferracotta generation refused or incomplete; no existing asset replaced.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
