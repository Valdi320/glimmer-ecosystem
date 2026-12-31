"""Generate reviewed, version-specific manifests; no tool installation or execution."""
import argparse,copy,hmac,json,pathlib,sys
from . import adopted_skills as a,model_profiles

def catalog():
    path=pathlib.Path(__file__).with_name("skill_recipes.json")
    return model_profiles.parse_arguments(path.read_text(encoding="utf-8"))

def list_recipes():
    return [{"id":k,"name":v["name"],"version":v["version"],"purpose":v["purpose"],"tested_sha256":v["tested_sha256"],"operations":list(v["operations"])} for k,v in sorted(catalog().items())]

def manifest(recipe,executable,sha):
    c=catalog()
    if recipe not in c:raise ValueError("Unknown reviewed recipe.")
    r=copy.deepcopy(c[recipe])
    if not isinstance(sha,str) or not a.HASH.fullmatch(sha):raise ValueError("An explicit reviewed executable digest is required.")
    m={"id":recipe,"name":r["name"],"version":r["version"],"aliases":[recipe],"purpose":r["purpose"],
       "guide":r["purpose"]+" Exact tested smoke outputs; recheck on a separately obtained trusted binary.",
       "sources":r["sources"],"runtime":{"executable":executable,"sha256":sha,"operations":r["operations"]}}
    a.validate(m);a.observed_binary(m)
    return {"manifest":m,"matches_tested_executable":hmac.compare_digest(sha,r["tested_sha256"]),"execution_performed":False,"adoption_performed":False}

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("list");m=sub.add_parser("manifest");m.add_argument("id");m.add_argument("--executable",required=True);m.add_argument("--sha256",required=True)
    args=p.parse_args()
    try:
        if args.action=="list":result={"recipes":list_recipes()}
        else:
            r=manifest(args.id,args.executable,args.sha256)
            # stdout is the manifest consumed by skills preview; notice stays on stderr.
            result=r["manifest"]
            print("Matches tested executable: "+str(r["matches_tested_executable"])+"; not adopted.",file=sys.stderr)
        print(json.dumps(result,ensure_ascii=False));return 0
    except (ValueError,OSError,TypeError,KeyError,RuntimeError,UnicodeError):
        print("Recipe refused; no tool execution or installation.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
