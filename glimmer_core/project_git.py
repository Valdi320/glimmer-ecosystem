"""Inspect a single expressly selected Git repository offline and read-only."""
import argparse,contextlib,json,os,pathlib,re,stat,sys,threading
from . import project_capabilities as caps,secure_files,code_qa as q,proof_qa

MAX_ROWS=256
CWD_LOCK=threading.Lock()
GIT_BASE=["/usr/bin/env","GIT_CONFIG_NOSYSTEM=1","GIT_CONFIG_GLOBAL=/dev/null",
          "GIT_OPTIONAL_LOCKS=0","GIT_TERMINAL_PROMPT=0","/usr/bin/git","--no-pager",
          "--git-dir=/work/.git","--work-tree=/work","-c","safe.directory=/work",
          "-c","core.fsmonitor=false","-c","core.hooksPath=/dev/null",
          "-c","core.untrackedCache=false"]
GIT_ARGS=GIT_BASE+["status","--porcelain=v1","-z",
          "--untracked-files=normal","--ignore-submodules=all","--no-renames"]
CONFIG_ARGS=GIT_BASE+["config","--no-includes","--name-only","--get-regexp",r"^(filter\.|include\.|includeif\.)"]
PREFLIGHT=q.PREFLIGHT.replace("print('GLIMMER_SANDBOX_OK')",
    "assert os.statvfs('/work').f_flag & os.ST_RDONLY\nprint('GLIMMER_SANDBOX_OK')")
GIT_CODES={"??"," M"," T"," A"," D","M ","MM","MT","MD","T ","TM","TT","TD",
           "A ","AM","AT","AD","D ","DD","AU","UD","UA","DU","AA","UU"}

def parse_status(output):
    if not isinstance(output,str) or len(output)>q.MAX_OUTPUT:raise ValueError("Invalid bounded Git result.")
    if not output:return {"entries":[],"omitted":0,"entry_count":0}
    if not output.endswith("\0"):raise ValueError("Incomplete Git result.")
    rows=output[:-1].split("\0")
    if len(rows)>MAX_ROWS:raise ValueError("Too many status entries.")
    entries=[];omitted=0;seen=set()
    for row in rows:
        if len(row)<4 or row[:2] not in GIT_CODES or row[2]!=" ":raise ValueError("Unrecognized Git status.")
        code,path=row[:2],row[3:]
        directory=path.endswith("/")
        parts=path.rstrip("/").split("/")
        if not parts or path.endswith("//") or any(x in ("",".","..") for x in parts) or path in seen:raise ValueError("Invalid repository-relative status path.")
        seen.add(path)
        # No private/hidden names, control characters or excluded build/log trees.
        if len(path)>300 or len(parts)>caps.MAX_DEPTH or any(not caps.safe_name(x) and x not in (".gitignore",".gitattributes") for x in parts):
            omitted+=1;continue
        entries.append({"code":code,"path":path,"directory":directory})
    return {"entries":entries,"omitted":omitted,"entry_count":len(rows)}

def nested_mounts(root):
    # A recursive read-only bind must not accidentally include a different
    # filesystem mounted beneath the explicitly selected repository.
    with open("/proc/self/mountinfo",encoding="utf-8") as f:
        for i,line in enumerate(f):
            if i>=10000:raise ValueError("Mount inventory too large.")
            fields=line.split()
            if len(fields)<6:raise ValueError("Invalid mount inventory.")
            name=re.sub(r"\\([0-7]{3})",lambda m:chr(int(m.group(1),8)),fields[4])
            path=pathlib.Path(name)
            if path!=root and path.is_relative_to(root):return True
    return False

def identity(st):
    return st.st_dev,st.st_ino,st.st_mode,st.st_size,st.st_mtime_ns,st.st_ctime_ns

def metadata(fd):
    # This first edition deliberately refuses linked worktrees/bare repositories.
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    child=os.open(".git",flags,dir_fd=fd)
    try:
        out=[identity(os.fstat(child))]
        for name in ("HEAD","index","config","config.worktree"):
            try:st=os.stat(name,dir_fd=child,follow_symlinks=False)
            except FileNotFoundError:
                if name in ("HEAD","config"):raise ValueError("Missing Git HEAD.") from None
                out.append(None);continue
            if not stat.S_ISREG(st.st_mode):raise ValueError("Unsupported Git metadata.")
            out.append(identity(st))
        return out
    finally:os.close(child)

@contextlib.contextmanager
def selected(root):
    with CWD_LOCK,secure_files.directory_fd(root) as fd:
        if nested_mounts(root):raise ValueError("Nested mounts refused.")
        before=metadata(fd)
        old=os.open(".",os.O_RDONLY|os.O_DIRECTORY)
        try:
            # Use relative bind of the explicitly opened directory. Unlike
            # re-resolving a user path, this stays anchored to the directory FD.
            os.fchdir(fd)
            if os.stat(".").st_ino!=os.fstat(fd).st_ino or os.stat(".").st_dev!=os.fstat(fd).st_dev:raise ValueError("Root changed.")
            yield fd,before
        finally:
            os.fchdir(old);os.close(old)

def inspect(root,*,confirm=False):
    if confirm is not True:raise ValueError("Explicit local repository inspection required.")
    p=caps.root_path(root)
    q.check_dependencies()
    if not (q.SYSTEM/"git").is_file():raise ValueError("System Git unavailable.")
    with selected(p) as (fd,before):
        pre=q.run_isolated(pathlib.Path("."),["/usr/bin/python3","-I","-B","-c",PREFLIGHT,
               os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],label="sandbox_preflight")
        if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":raise ValueError("Read-only offline sandbox unavailable.")
        # Configured clean/smudge/process filters may execute project commands
        # on status. This read-only first edition refuses them rather than
        # evaluating them or silently changing Git's interpretation.
        conf=q.run_isolated(pathlib.Path("."),CONFIG_ARGS,timeout=5,label="git_filter_config")
        if conf["returncode"]!=1 or conf["timeout"] or conf["output_incomplete"] or conf["output"]!="":
            raise ValueError("Configured filters/includes or unconfirmed Git config; status refused.")
        first=q.run_isolated(pathlib.Path("."),GIT_ARGS,timeout=8,label="git_status")
        if not proof_qa.clean(first):raise ValueError("Git status unavailable.")
        rows=parse_status(first["output"])
        if metadata(fd)!=before or nested_mounts(p):raise ValueError("Git metadata changed during inspection.")
        with secure_files.directory_fd(p) as current:
            if (os.fstat(current).st_dev,os.fstat(current).st_ino)!=(os.fstat(fd).st_dev,os.fstat(fd).st_ino):raise ValueError("Selected repository changed.")
    return {"status":"observed","read_only":True,"offline":True,"paths_redacted":rows["omitted"]>0,
            "entries":rows["entries"],"omitted":rows["omitted"],"entry_count":rows["entry_count"],
            "atomic_snapshot":False,"model_disclosure":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",required=True)
    parser.add_argument("--confirm-inspection",action="store_true")
    a=parser.parse_args()
    try:
        print(json.dumps(inspect(a.root,confirm=a.confirm_inspection),ensure_ascii=False));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,RecursionError):
        print("Read-only Git status refused or unconfirmed; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
