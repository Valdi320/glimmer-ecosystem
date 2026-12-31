"""Portable local image handoff plan and complete PNG artifact verification."""
import argparse, hashlib, io, json, pathlib, sys
from . import adopted_skills, model_profiles, secure_files, router
from .cli import bounded_input

MAX_PNG=12*1024*1024

def normalize(spec):
    if not isinstance(spec,dict) or set(spec)!={"mode","subject","style","size","count","seed","visible_text","reference_sha256"}:
        raise ValueError("Explicit local image request required.")
    mode=spec["mode"];style=spec["style"]
    if mode not in ("generate","edit") or style not in ("photorealistic","illustration","typography"):
        raise ValueError("Invalid image mode or style.")
    subject=adopted_skills.text(spec["subject"],1600)
    if any(c in subject for c in "\r\n\t"):raise ValueError("Use a single-line visual subject.")
    if type(spec["size"]) is not int or spec["size"] not in (512,1024):
        raise ValueError("Select 512 or 1024 pixels.")
    if type(spec["count"]) is not int or not 1<=spec["count"]<=4:
        raise ValueError("Select one to four outputs.")
    if type(spec["seed"]) is not int or not 0<=spec["seed"]<2**31:
        raise ValueError("Explicit nonnegative reproducible seed required.")
    lettering=spec["visible_text"]
    if not isinstance(lettering,list) or len(lettering)>6:
        raise ValueError("Zero to six exact lettering items.")
    for item in lettering:
        adopted_skills.text(item,120)
        if any(c in item for c in '\r\n\t"'):raise ValueError("Invalid lettering.")
        if item.casefold() in subject.casefold():
            raise ValueError("Put exact lettering only in visible_text, not the subject.")
    if len(set(lettering))!=len(lettering):raise ValueError("Duplicate lettering.")
    ref=spec["reference_sha256"]
    if mode=="edit":
        if spec["count"]!=1 or not isinstance(ref,str) or not adopted_skills.HASH.fullmatch(ref):
            raise ValueError("An edit requires one explicitly fingerprinted reference.")
    elif ref is not None:raise ValueError("Reference only applies to edits.")
    if style=="typography" and not lettering:raise ValueError("Typography requires exact visible text.")
    return spec

def plan(spec):
    spec=normalize(spec)
    # Native photo_image selects FLUX for edits and Z-Image for visible text.
    backend="flux2-klein" if spec["mode"]=="edit" or not spec["visible_text"] else "z-image-turbo"
    if spec["mode"]=="edit":
        prompt="Edit the reference image. Preserve all details not requested to change. "+spec["subject"]
    else:
        lead={"photorealistic":"Photorealistic editorial photograph, natural light and realistic detail. ",
              "illustration":"Illustration. ","typography":"Typography-focused visual composition. "}[spec["style"]]
        prompt=lead+spec["subject"]
    if spec["visible_text"]:
        prompt+=' Visible lettering: '+ '; '.join(json.dumps(t,ensure_ascii=False) for t in spec["visible_text"])+'. All other surfaces are unlettered.'
    if len(prompt.encode())>2800 or router.contains_secret(prompt):raise ValueError("Prompt exceeds safe bound.")
    parameters={"width":spec["size"],"height":spec["size"],"count":spec["count"],"seed":spec["seed"],
                "steps":4 if backend=="flux2-klein" else 8}
    if backend=="flux2-klein":parameters|={"sampling_method":"euler","scheduler":"flux2","cfg_scale":1.0}
    binding={"request":spec,"backend":backend,"prompt":prompt,"parameters":parameters}
    return binding|{"plan_sha256":adopted_skills.digest(binding),"generation_performed":False,
                    "exact_lettering_certified":False,"external_engine_required":True}

def png_bytes(path):
    p=pathlib.Path(path)
    if not p.is_absolute() or ".." in p.parts:raise ValueError("Select explicit absolute PNG file.")
    with secure_files.directory_fd(p.parent) as fd:
        raw,st=secure_files.read_at(fd,p.name,MAX_PNG,with_stat=True)
        if st.st_nlink!=1:raise ValueError("Hardlinked input refused.")
    if not 1024<=len(raw)<=MAX_PNG:raise ValueError("PNG byte limit.")
    return raw

def decode_png(raw,*,size=None,generated=True):
    try:
        from PIL import Image,ImageStat
    except ImportError as exc:raise RuntimeError("Optional installed Pillow required to verify images.") from exc
    # Header check before decoding prevents oversized images and animated PNGs.
    with Image.open(io.BytesIO(raw)) as im:
        if im.format!="PNG" or im.width<1 or im.height<1 or im.width>2048 or im.height>2048 or getattr(im,"n_frames",1)!=1:
            raise ValueError("Invalid bounded single-frame PNG.")
        if size is not None and im.size!=(size,size):raise ValueError("Wrong image dimensions.")
        im.verify()
    with Image.open(io.BytesIO(raw)) as im:
        im.load()
        # Transparent images composed over white still need visible content.
        if generated:
            rgba=im.convert("RGBA")
            background=Image.new("RGBA",rgba.size,"white")
            background.alpha_composite(rgba)
            if max(ImageStat.Stat(background.convert("RGB")).stddev)<8:
                raise ValueError("Output appears practically empty.")
        return {"width":im.width,"height":im.height,"format":"PNG","bytes":len(raw),
                "sha256":hashlib.sha256(raw).hexdigest(),"complete_decode":True}

def verify(spec,approval,outputs,*,reference=None,confirm=False):
    if confirm is not True:raise ValueError("Explicit local image verification required.")
    p=plan(spec)
    if p["plan_sha256"]!=approval:raise ValueError("Reviewed image request changed.")
    if not isinstance(outputs,list) or len(outputs)!=spec["count"] or len(set(outputs))!=len(outputs):
        raise ValueError("Select the exact planned number of distinct PNG files.")
    ref_result=None
    if spec["mode"]=="edit":
        if reference is None:raise ValueError("Select approved reference.")
        ref_result=decode_png(png_bytes(reference),generated=False)
        if ref_result["sha256"]!=spec["reference_sha256"]:raise ValueError("Reference fingerprint mismatch.")
    elif reference is not None:raise ValueError("Reference not requested.")
    observations=[]
    for path in outputs:
        observation=decode_png(png_bytes(path),size=spec["size"])
        if any(x["sha256"]==observation["sha256"] for x in observations):
            raise ValueError("Duplicate image content.")
        if ref_result and observation["sha256"]==ref_result["sha256"]:
            raise ValueError("Unchanged reference is not an edit result.")
        observations.append(observation)
    # Re-read each selected path, and re-check any reference, so a partially
    # changed output cannot receive the earlier digest.
    if any(hashlib.sha256(png_bytes(path)).hexdigest()!=item["sha256"] for path,item in zip(outputs,observations)):
        raise ValueError("Output changed during verification.")
    if ref_result and hashlib.sha256(png_bytes(reference)).hexdigest()!=ref_result["sha256"]:
        raise ValueError("Reference changed during verification.")
    return {"status":"structurally_verified_png_artifacts","plan_sha256":approval,"outputs":observations,
            "reference":ref_result,"visual_quality_certified":False,"exact_lettering_certified":False,
            "generation_performed_by_this_command":False,"production_actions_executed":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("plan","verify"))
    parser.add_argument("--approve")
    parser.add_argument("--output",action="append",default=[])
    parser.add_argument("--reference")
    parser.add_argument("--confirm",action="store_true")
    a=parser.parse_args()
    try:
        spec=model_profiles.parse_arguments(bounded_input(16000))
        result=plan(spec) if a.action=="plan" else verify(spec,a.approve,a.output,reference=a.reference,confirm=a.confirm)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,UnicodeError,RecursionError,OverflowError,SyntaxError):
        print("Image plan or artifact verification refused; no image generated or changed.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
