"""Bounded SQLite fixture testing, isolated offline, with a separate exact oracle."""
import argparse
import hashlib
import json
import math
import os
import pathlib
import re
import sys
import tempfile
from . import code_qa as q, model_profiles, secure_files

MAX_ROWS=500
MAX_COLUMNS=64
MAX_RESULT=24000
MAX_DATABASE=64*1024*1024

# This fixed worker is never replaced by request content.
RUNNER=r'''
import json,sqlite3,sys
data=json.load(open('/work/input.json',encoding='utf-8'))
snapshot=data.get('snapshot',False)
c=sqlite3.connect('file:/work/db.sqlite?mode=ro&immutable=1' if snapshot else ':memory:',uri=snapshot,isolation_level=None)
c.enable_load_extension(False)
c.execute('PRAGMA trusted_schema=OFF')
c.execute('PRAGMA temp_store=MEMORY')
assert c.execute('PRAGMA trusted_schema').fetchone()==(0,)
for name,limit in [('LENGTH',65536),('SQL_LENGTH',50000),('COLUMN',64),('EXPR_DEPTH',100),('COMPOUND_SELECT',20),('VDBE_OP',100000),('FUNCTION_ARG',32),('ATTACHED',0),('LIKE_PATTERN_LENGTH',4096),('VARIABLE_NUMBER',100),('TRIGGER_DEPTH',0)]:
    c.setlimit(getattr(sqlite3,'SQLITE_LIMIT_'+name),limit)
functions=set('abs avg count coalesce concat concat_ws glob hex ifnull iif instr length like lower ltrim max min nullif replace round rtrim sign substr substring sum total trim typeof unicode upper quote printf format group_concat string_agg json json_array json_extract json_object json_type json_valid row_number rank dense_rank lag lead first_value last_value nth_value ntile percent_rank cume_dist'.split())
read_actions={sqlite3.SQLITE_SELECT,sqlite3.SQLITE_RECURSIVE}
allowed_tables=None
def allowed(action,a,b,db,origin,setup=False):
    if setup and origin is not None: return sqlite3.SQLITE_DENY
    if action in read_actions:return sqlite3.SQLITE_OK
    if action==sqlite3.SQLITE_FUNCTION:return sqlite3.SQLITE_OK if (b or '').lower() in functions else sqlite3.SQLITE_DENY
    if action==sqlite3.SQLITE_READ:
        return sqlite3.SQLITE_OK if (db=='main' or (db is None and b=='' and bool(a))) and (setup or (not (a or '').lower().startswith('sqlite_') and (allowed_tables is None or a in allowed_tables))) else sqlite3.SQLITE_DENY
    if setup and db=='main':
        if action==sqlite3.SQLITE_CREATE_TABLE and not (a or '').lower().startswith('sqlite_'):return sqlite3.SQLITE_OK
        if action==sqlite3.SQLITE_INSERT and (not (a or '').lower().startswith('sqlite_') or a=='sqlite_master'):return sqlite3.SQLITE_OK
        if action==sqlite3.SQLITE_UPDATE and a=='sqlite_master':return sqlite3.SQLITE_OK
        if action==sqlite3.SQLITE_CREATE_INDEX and not (b or '').lower().startswith('sqlite_'):return sqlite3.SQLITE_OK
        if action==sqlite3.SQLITE_REINDEX:return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY
budget=0
def progress():
    global budget
    budget+=1
    return budget>10000
c.set_progress_handler(progress,1000)
try:
    if snapshot:
        # Fixed inspection, no user SQL yet. Reject virtual/shadow tables and views.
        schema=c.execute('PRAGMA main.table_list').fetchall()
        if any(row[2]!='table' for row in schema):raise ValueError('unsupported schema')
        allowed_tables={row[1] for row in schema if row[0]=='main' and not row[1].lower().startswith('sqlite_')}
        if c.execute("SELECT 1 FROM main.sqlite_schema WHERE type='trigger' LIMIT 1").fetchone():raise ValueError('unsupported schema')
    else:
        c.set_authorizer(lambda *a:allowed(*a,setup=True))
        c.executescript(data['setup'])
        c.set_authorizer(None)
    c.execute('PRAGMA query_only=ON')
    assert c.execute('PRAGMA query_only').fetchone()==(1,)
    c.set_authorizer(allowed)
    cur=c.execute(data['query'])
    if cur.description is None:raise ValueError('query did not produce rows')
    cols=[x[0] for x in cur.description]
    rows=[]
    for row in cur:
        if len(rows)>=500:raise ValueError('row limit')
        rows.append(list(row))
        if len(json.dumps({'columns':cols,'rows':rows},ensure_ascii=True,allow_nan=False,separators=(',',':')))>24000:
            raise ValueError('result limit')
    print(json.dumps({'columns':cols,'rows':rows},ensure_ascii=True,allow_nan=False,separators=(',',':')))
except (sqlite3.Error,ValueError,TypeError,OverflowError,MemoryError):
    print('SQL_REFUSED_OR_FAILED')
    sys.exit(3)
finally:
    c.close()
'''

def dump(obj):
    return json.dumps(obj,ensure_ascii=True,allow_nan=False,separators=(",",":"))

def result_shape(value):
    if not isinstance(value,dict) or set(value)!={"columns","rows"}:
        raise ValueError("Expected columns and ordered rows.")
    cols,rows=value["columns"],value["rows"]
    if not isinstance(cols,list) or not 1<=len(cols)<=MAX_COLUMNS or any(not isinstance(x,str) or len(x)>256 or "\0" in x for x in cols):
        raise ValueError("Invalid column names.")
    if not isinstance(rows,list) or len(rows)>MAX_ROWS:raise ValueError("Invalid rows.")
    for row in rows:
        if not isinstance(row,list) or len(row)!=len(cols):raise ValueError("Invalid row width.")
        for x in row:
            if x is None:continue
            if type(x) is int and -(2**63)<=x<2**63:continue
            if type(x) is float and math.isfinite(x):continue
            if type(x) is str and len(x)<=4096 and "\0" not in x:continue
            raise ValueError("Unsupported SQL cell.")
    if len(dump(value))>MAX_RESULT:raise ValueError("Result exceeds output limit.")
    return value

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={"setup","query","expected"}:raise ValueError("Explicit SQL fixture, query and oracle required.")
    q.safe_text(spec["setup"],50000)
    query=q.safe_text(spec["query"],30000)
    # Require explicit SELECT or WITH. The SQLite authorizer also guards all statements.
    if not re.match(r"\s*(?:SELECT|WITH)\b",query,re.I):raise ValueError("Only one SELECT or WITH query is allowed.")
    result_shape(spec["expected"])
    return spec

def success(step):
    return step["returncode"]==0 and not step["timeout"] and not step["output_incomplete"]

def _run(spec,*,snapshot_bytes=None):
    spec=validate(spec)
    q.check_dependencies()
    payload=dump({"setup":spec["setup"],"query":spec["query"],"snapshot":snapshot_bytes is not None}).encode("utf-8")
    result={"status":"sandbox_unavailable","input_sha256":hashlib.sha256(payload).hexdigest(),"steps":[]}
    with tempfile.TemporaryDirectory(prefix="glimmer-sql-") as name:
        work=pathlib.Path(name)
        (work/"input.json").write_bytes(payload)
        (work/"run.py").write_text(RUNNER,encoding="utf-8")
        if snapshot_bytes is not None:
            (work/"db.sqlite").write_bytes(snapshot_bytes)
            (work/"db.sqlite").chmod(0o400)
        def phase(argv,label,timeout):
            step=q.run_isolated(work,argv,timeout=timeout,writable=False,label=label)
            result["steps"].append({k:v for k,v in step.items() if k!="output"})
            return step
        pre=phase(["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],"sandbox_preflight",5)
        if not success(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        r=phase(["/usr/bin/python3","-I","-B","/work/run.py"],"sqlite_fixture",10)
        result["status"]="query_refused_or_failed"
        if not success(r):return result
        try:actual=result_shape(model_profiles.parse_arguments(r["output"]))
        except (ValueError,TypeError,UnicodeError,KeyError):return result
        result["actual"]=actual
        # JSON spelling distinguishes SQLite integers from real numbers, and row order is exact.
        result["status"]="tests_pass" if (actual["columns"]==spec["expected"]["columns"] and dump(actual["rows"])==dump(spec["expected"]["rows"])) else "oracle_mismatch"
        return result

def run(spec):
    return _run(spec)

def snapshot_read(filename,expected_sha):
    if not isinstance(filename,str) or not 1<=len(filename)<=4096 or not isinstance(expected_sha,str) or not re.fullmatch(r"[a-f0-9]{64}",expected_sha):
        raise ValueError("Explicit database path and SHA-256 required.")
    p=pathlib.Path(filename)
    if not p.is_absolute() or ".." in p.parts or filename.startswith("//") or p.as_posix()!=filename or p.name.endswith(("-wal","-shm","-journal")):
        raise ValueError("Canonical database path required.")
    def identity(st):
        return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_mode,st.st_uid)
    with secure_files.directory_fd(p.parent) as parent:
        def no_sidecars():
            for suffix in ("-wal","-shm","-journal"):
                try:os.stat(p.name+suffix,dir_fd=parent,follow_symlinks=False)
                except FileNotFoundError:continue
                raise ValueError("Database sidecar exists; use a closed non-WAL snapshot.")
        no_sidecars()
        data,st=secure_files.read_at(parent,p.name,MAX_DATABASE,private=True,with_stat=True)
        no_sidecars()
        if identity(st)!=identity(os.stat(p.name,dir_fd=parent,follow_symlinks=False)):
            raise ValueError("Database changed during snapshot.")
    if hashlib.sha256(data).hexdigest()!=expected_sha:raise ValueError("Database hash changed.")
    if len(data)<100 or data[:16]!=b"SQLite format 3\x00" or data[18:20]!=b"\x01\x01":
        raise ValueError("Only rollback-mode SQLite files are supported.")
    page=int.from_bytes(data[16:18],"big")
    if page==1:page=65536
    if not 512<=page<=65536 or page&(page-1) or len(data)%page:
        raise ValueError("Invalid SQLite page structure.")
    return data,identity(st)

def snapshot_run(spec,filename,sha,*,confirmed_closed=False,confirmed_read=False):
    if confirmed_closed is not True or confirmed_read is not True:
        raise ValueError("Explicit closed-database and read confirmations required.")
    if not isinstance(spec,dict) or set(spec)!={"query","expected"}:
        raise ValueError("Snapshot accepts only query and expected; setup is forbidden.")
    fixture=validate(dict(spec,setup=""))
    data,before=snapshot_read(filename,sha)
    result=_run(fixture,snapshot_bytes=data)
    try:
        # Re-read with the same digest, private-file checks and sidecar guard.
        _,after=snapshot_read(filename,sha)
        if before!=after:raise ValueError("Snapshot identity changed.")
    except (ValueError,OSError):
        return {"status":"snapshot_changed","database_sha256":sha}
    result["database_sha256"]=sha
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-test",action="store_true",required=True)
    parser.add_argument("--database")
    parser.add_argument("--database-sha256")
    parser.add_argument("--confirm-closed-db",action="store_true")
    parser.add_argument("--confirm-read",action="store_true")
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(200001)
        if len(raw)>200000:raise ValueError("Input too large.")
        spec=model_profiles.parse_arguments(raw.decode("utf-8"))
        if args.database is not None:
            result=snapshot_run(spec,args.database,args.database_sha256,confirmed_closed=args.confirm_closed_db,confirmed_read=args.confirm_read)
        else:
            if args.database_sha256 or args.confirm_closed_db or args.confirm_read:raise ValueError("Snapshot flags require a database.")
            result=run(spec)
        print(dump(result));return 0 if result["status"]=="tests_pass" else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("SQL QA unavailable or refused; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
