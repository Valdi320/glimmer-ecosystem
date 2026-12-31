"""Generate a bounded built-in garment simulation with trusted Muslin 2.1.0."""
import argparse,hashlib,json,os,pathlib,sys,tempfile
from . import bob_asset,bob_build,code_qa,secure_files,session_transfer,model_profiles

TEMPLATES=("tshirt","panel","drape","stack","layered","ensemble")
FABRICS=("cotton-poplin","denim","silk","knit-jersey","wool","leather","linen","canvas")
COUNTS=("particle_count","triangle_count","stitch_constraint_count","sewing_relation_count","step_count")
METRICS=("total_area_m2","fabric_mass_kg","simulated_time_s","stretch_error_max_ratio","stretch_error_mean_ratio","stitch_gap_max_mm","stitch_gap_mean_mm","max_speed_m_s","kinetic_energy_j")

def spec_of(value):
    if not isinstance(value,dict) or not set(value)<={"template","steps","spacing_mm","fabric","body_size"}:raise ValueError("Invalid garment request.")
    s={"template":"tshirt","steps":40,"spacing_mm":35,"fabric":"cotton-poplin","body_size":"m",**value}
    if s["template"] not in TEMPLATES or s["fabric"] not in FABRICS or s["body_size"] not in ("s","m","l"):raise ValueError("Invalid preset.")
    if type(s["steps"]) is not int or not 1<=s["steps"]<=240 or type(s["spacing_mm"]) is not int or not 15<=s["spacing_mm"]<=80:raise ValueError("Invalid simulation bounds.")
    return s

def trusted(value):
    if not isinstance(value,str) or not 1<=len(value)<=4096:raise ValueError("Explicit Muslin binary required.")
    p=pathlib.Path(value)
    if not p.is_absolute() or ".." in p.parts or p.name!="muslin":raise ValueError("Select exact Muslin binary.")
    with secure_files.directory_fd(p.parent):
        if p.is_symlink() or not p.is_file() or not os.access(p,os.X_OK):raise ValueError("Trusted real Muslin binary required.")
    return p

def normalize(report,spec):
    data=model_profiles.parse_arguments(report)
    if not isinstance(data,dict) or data.get("muslin_version")!="2.1.0" or not isinstance(data.get("simulation"),dict):raise ValueError("Invalid report.")
    s=data["simulation"];out={}
    for k in COUNTS:
        v=s.get(k)
        if type(v) is not int or v<0:raise ValueError("Invalid simulation count.")
        out[k]=v
    if not out["particle_count"] or not out["triangle_count"] or out["step_count"]!=spec["steps"]:raise ValueError("Incomplete simulation.")
    for k in METRICS:
        v=s.get(k)
        if not bob_asset.finite(v) or v<0:raise ValueError("Invalid simulation metric.")
        out[k]=v
    if min(out["total_area_m2"],out["fabric_mass_kg"],out["simulated_time_s"])<=0:raise ValueError("Empty simulation.")
    if out["stretch_error_mean_ratio"]>out["stretch_error_max_ratio"] or out["stitch_gap_mean_mm"]>out["stitch_gap_max_mm"]:raise ValueError("Inconsistent report.")
    for k in ("bounds_min_m","bounds_max_m"):
        if not bob_asset.vector(s.get(k)):raise ValueError("Invalid bounds.")
        out[k]=s[k]
    if any(a>b for a,b in zip(out["bounds_min_m"],out["bounds_max_m"])):raise ValueError("Inverted bounds.")
    if s.get("self_collision") is not True:raise ValueError("Self collision disabled.")
    if s.get("fabric")!=spec["fabric"].replace("-","_") or s.get("body_size")!={"s":"small","m":"medium","l":"large"}[spec["body_size"]]:raise ValueError("Requested preset not observed.")
    out.update(fabric=s["fabric"],body_size=s["body_size"])
    return out

def checked(phase):
    if phase["returncode"]!=0 or phase["timeout"] or phase["output_incomplete"]:raise ValueError("Incomplete bounded Muslin phase.")
    return phase["output"]

def generate(value,*,muslin,bob,candidate,confirm_trusted_runtime=False,confirm_create_candidate=False,runner=code_qa.run_isolated):
    if confirm_trusted_runtime is not True or confirm_create_candidate is not True:raise ValueError("Explicit runtime and creation approval required.")
    spec=spec_of(value);binary=trusted(muslin);bob_asset.trusted_bob(bob);p=bob_build.asset_path(candidate)
    code_qa.check_dependencies()
    with secure_files.directory_fd(p.parent) as parent:
        identity=session_transfer.destination_identity(parent)
        secure_files.patch_require_absent(parent,p.name)
        with tempfile.TemporaryDirectory(prefix="glimmer-muslin-") as directory:
            w=pathlib.Path(directory)
            def phase(args,timeout,write=False):
                return checked(runner(w,args,timeout=timeout,writable=write,muslin=binary,label="muslin-phase"))
            if phase(["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],5).strip()!="GLIMMER_SANDBOX_OK":raise ValueError("Sandbox unavailable.")
            if phase(["/opt/muslin","--version"],5).strip()!="muslin 2.1.0":raise ValueError("Unsupported Muslin version.")
            phase(["/opt/muslin","new","--template",spec["template"],"/work/pattern.muslin"],5,True)
            with secure_files.directory_fd(w) as fd:
                pattern,st=secure_files.read_at(fd,"pattern.muslin",256000,with_stat=True)
                if st.st_nlink!=1:raise ValueError("Invalid pattern.")
            opened=model_profiles.parse_arguments(phase(["/opt/muslin","open","--json","/work/pattern.muslin"],5))
            if not isinstance(opened,dict) or type(opened.get("piece_count")) is not int or not 1<=opened["piece_count"]<=64:raise ValueError("Invalid pattern report.")
            phase(["/opt/muslin","simulate","/work/pattern.muslin","--steps",str(spec["steps"]),"--spacing",str(spec["spacing_mm"]),"--avatar","--fabric",spec["fabric"],"--body-size",spec["body_size"],"--summary","/work/report.json","--glb","/work/candidate.glb"],20,True)
            with secure_files.directory_fd(w) as fd:
                raw,st=secure_files.read_at(fd,"candidate.glb",bob_asset.MAX_ASSET,with_stat=True)
                if st.st_nlink!=1 or secure_files.read_at(fd,"pattern.muslin",256000)!=pattern:raise ValueError("Temporary output altered.")
                report=secure_files.read_at(fd,"report.json",32000).decode("utf-8")
            metrics=normalize(report,spec);bob_asset.validate_glb(raw)
            inspection=bob_asset.inspect(str(w/"candidate.glb"),bob=bob,confirm_trusted_runtime=True,runner=runner)
            digest=hashlib.sha256(raw).hexdigest()
            if inspection["asset_sha256"]!=digest or sum(x["tris"] for x in inspection["parts"])!=metrics["triangle_count"]:raise ValueError("GLB/report mismatch.")
        bob_build.save_at(parent,p,identity,raw)
    return {"status":"simulated_candidate_created","spec":spec,"pattern_sha256":hashlib.sha256(pattern).hexdigest(),"piece_count":opened["piece_count"],"candidate":str(p),"candidate_sha256":digest,"simulation":metrics,"mesh_inspection":inspection,"visual_quality_certified":False,"wearable_motion_verified":False,"simulation_settled_certified":False,"production_assets_replaced":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ("muslin","bob","candidate"):parser.add_argument("--"+k,required=True)
    for k in ("confirm-trusted-runtime","confirm-create-candidate"):parser.add_argument("--"+k,action="store_true",required=True)
    a=parser.parse_args()
    try:
        spec=model_profiles.parse_arguments(sys.stdin.buffer.read(8193).decode("utf-8"))
        print(json.dumps(generate(spec,**vars(a)),ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print("Muslin generation refused or incomplete; no existing asset replaced.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
