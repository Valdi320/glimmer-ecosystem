"""One explicit local workspace; no models, tools, grants or network by default."""
import argparse
import json
import os
import pathlib
import sys
import uuid
from . import secure_files, session_store, goals, project_capabilities, languages, model_profiles

LAYOUT={"version":1,"stores":["sessions","goals","permissions","languages"]}
MARKER="workspace.json"

def identity(fd):
    st=os.fstat(fd)
    return (st.st_dev,st.st_ino)

def dedicated(value):
    if not isinstance(value,str) or not 1<=len(value)<=500:raise ValueError("Choose a dedicated absolute path.")
    p=pathlib.Path(value)
    if not p.is_absolute() or str(p)!=value or p==pathlib.Path.home() or len(p.parts)<3 or not all(project_capabilities.safe_name(x) for x in p.parts[1:]):
        raise ValueError("Choose a dedicated project directory, not an entire home.")
    return p

def guide_selection(values):
    if not isinstance(values,list) or len(values)>27 or len(set(values))!=len(values):raise ValueError("Invalid guide selection.")
    available=languages.load_bundle()
    if any(v not in available for v in values):raise ValueError("Unknown guide.")
    return sorted(values)

def inspect_workspace(value):
    root=dedicated(value)
    with secure_files.directory_fd(root) as fd:
        st=os.fstat(fd)
        if st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError("Private workspace required.")
        raw,meta=secure_files.read_at(fd,MARKER,4096,private=True,with_stat=True)
        if meta.st_nlink!=1 or model_profiles.parse_arguments(raw.decode("utf-8"))!=LAYOUT:
            raise ValueError("Invalid workspace marker.")
        rootid=identity(fd)
        sessions=session_store.Store(root/"sessions").inspect()
        goal=goals.GoalStore(root/"goals").get()
        grants=project_capabilities.Registry(root/"permissions").status()
        guides=languages.Registry(root/"languages").status()
        with secure_files.directory_fd(root) as check:
            if identity(check)!=rootid:raise ValueError("Workspace changed.")
    return {"status":"workspace_ready","workspace":str(root),
            "session_count":len(sessions["sessions"]),"invalid_sessions":len(sessions["invalid"]),
            "goal_revision":goal["revision"],"active_goal":bool(goal["active"]),
            "grants":len(grants["grants"]),"enabled_guides":len(guides["enabled"]),
            "model_configured":False,"network_used":False,
            "assistant_argv":["glimmer","assistant","--interactive","--store",str(root/"sessions"),"--endpoint","http://127.0.0.1:PORT","--model","YOUR_LOCAL_MODEL"]}

class Incomplete(ValueError):
    def __init__(self,stage):self.stage=str(stage);super().__init__("Incomplete workspace; staged files preserved.")

def initialize(value,enable_guides):
    root=dedicated(value);selection=guide_selection(enable_guides)
    with secure_files.directory_fd(root.parent) as parent:
        st=os.fstat(parent)
        if st.st_uid!=os.getuid() or st.st_mode&0o022:raise ValueError("Choose a user-owned parent with no group/world write.")
        parentid=identity(parent)
        try:os.stat(root.name,dir_fd=parent,follow_symlinks=False)
        except FileNotFoundError:pass
        else:raise ValueError("Workspace already exists; inspect it instead.")
        # Stage privately next to destination, then publish no-clobber as one
        # directory. Failures leave a separate incomplete directory for review.
        visible_name="glimmer-workspace-staging-"+uuid.uuid4().hex
        os.mkdir(visible_name,mode=0o700,dir_fd=parent)
        stage=root.parent/visible_name
        with secure_files.directory_fd(stage) as stage_fd:
            stageid=identity(stage_fd)
        def verify_stage():
            with secure_files.directory_fd(root.parent) as check:
                if identity(check)!=parentid:raise ValueError("Workspace parent changed.")
            with secure_files.directory_fd(stage) as check:
                if identity(check)!=stageid:raise ValueError("Staging directory changed.")
        try:
            for store in (session_store.Store(stage/"sessions"),goals.GoalStore(stage/"goals"),
                          project_capabilities.Registry(stage/"permissions"),languages.Registry(stage/"languages")):
                verify_stage();store.initialize()
            for guide in selection:
                verify_stage();languages.Registry(stage/"languages").enable(guide)
            verify_stage()
            secure_files.write_new(stage/MARKER,json.dumps(LAYOUT,sort_keys=True,separators=(",",":")).encode())
            result=inspect_workspace(str(stage))
            if result["session_count"] or result["invalid_sessions"] or result["active_goal"] or result["grants"] or result["enabled_guides"]!=len(selection):
                raise ValueError("Unexpected initial state.")
            verify_stage()
            secure_files._patch_rename_noreplace(parent,visible_name,root.name)
            os.fsync(parent)
        except (ValueError,OSError,RuntimeError,UnicodeError,TypeError):
            raise Incomplete(stage)
    return inspect_workspace(str(root))

def chat(value,endpoint,model,*,confirm_local_disclosure=False,session=None,auth_env=None,assistant_main=None):
    if confirm_local_disclosure is not True:raise ValueError("Confirm local model disclosure.")
    if not isinstance(endpoint,str) or not isinstance(model,str) or not endpoint or not model:raise ValueError("Explicit local model required.")
    inspect_workspace(value)
    # Reuse the assistant's existing LocalModel validation and session logic.
    from . import assistant
    argv=["glimmer assistant","--interactive","--store",str(dedicated(value)/"sessions"),"--endpoint",endpoint,"--model",model]
    if session:argv.extend(["--session",session])
    if auth_env:argv.extend(["--auth-env",auth_env])
    original=sys.argv
    try:
        sys.argv=argv
        return (assistant_main or assistant.main)()
    finally:sys.argv=original

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("init","inspect","chat"))
    parser.add_argument("--workspace",required=True)
    parser.add_argument("--enable-guide",action="append",default=[])
    parser.add_argument("--endpoint")
    parser.add_argument("--model")
    parser.add_argument("--session")
    parser.add_argument("--auth-env")
    parser.add_argument("--confirm-local-disclosure",action="store_true")
    args=parser.parse_args()
    try:
        if args.action!="init" and args.enable_guide:raise ValueError("Guide selection only while initializing.")
        if args.action=="chat":
            return chat(args.workspace,args.endpoint,args.model,confirm_local_disclosure=args.confirm_local_disclosure,session=args.session,auth_env=args.auth_env)
        if any((args.endpoint,args.model,args.session,args.auth_env,args.confirm_local_disclosure)):raise ValueError("Chat-only options.")
        result=initialize(args.workspace,args.enable_guide) if args.action=="init" else inspect_workspace(args.workspace)
        print(json.dumps(result,ensure_ascii=True));return 0
    except Incomplete as exc:
        print(json.dumps({"status":"incomplete_or_unverified","stage":exc.stage,"inspect_destination_before_retry":True}),file=sys.stderr)
        return 2
    except (ValueError,OSError,RuntimeError,UnicodeError,TypeError,KeyError):
        print("Workspace refused or unverified. No existing workspace is overwritten.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
