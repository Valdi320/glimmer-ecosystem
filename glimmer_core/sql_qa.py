"""Bounded SQLite fixture testing, isolated offline, with a separate exact oracle."""
import argparse
import hashlib
import json
import math
import os
import pathlib
import sys
import tempfile
from . import code_qa as q, model_profiles

MAX_ROWS=500
MAX_COLUMNS=64
MAX_RESULT=24000

# This fixed worker is never replaced by request content.
RUNNER=r'''
import json,sqlite3,sys
data=json.load(open('/work/input.json',encoding='utf-8'))
c=sqlite3.connect(':memory:',isolation_level=None)
c.enable_load_extension(False)
c.execute('PRAGMA trusted_schema=OFF')
c.execute('PRAGMA temp_store=MEMORY')
assert c.execute('PRAGMA trusted_schema').fetchone()==(0,)
for name,limit in [('LENGTH',65536),('SQL_LENGTH',50000),('COLUMN',64),('EXPR_DEPTH',100),('COMPOUND_SELECT',20),('VDBE_OP',100000),('FUNCTION_ARG',32),('ATTACHED',0),('LIKE_PATTERN_LENGTH',4096),('VARIABLE_NUMBER',100),('TRIGGER_DEPTH',0)]:
    c.setlimit(getattr(sqlite3,'SQLITE_LIMIT_'+name),limit)
functions=set('abs avg count coalesce concat concat_ws glob hex ifnull iif instr length like lower ltrim max min nullif replace round rtrim sign substr substring sum total trim typeof unicode upper quote printf format group_concat string_agg json json_array json_extract json_object json_type json_valid row_number rank dense_rank lag lead first_value last_value nth_value ntile percent_rank cume_dist'.split())
read_actions={sqlite3.SQLITE_SELECT,sqlite3.SQLITE_RECURSIVE}
def allowed(action,a,b,db,origin,setup=False):
    if setup and origin is not None: return sqlite3.SQLITE_DENY
    if action in read_actions:return sqlite3.SQLITE_OK
    if action==sqlite3.SQLITE_FUNCTION:return sqlite3.SQLITE_OK if (b or '').lower() in functions else sqlite3.SQLITE_DENY
    if action==sqlite3.SQLITE_READ:
        return sqlite3.SQLITE_OK if (db=='main' or (db is None and b=='' and bool(a))) and (setup or not (a or '').lower().startswith('sqlite_')) else sqlite3.SQLITE_DENY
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
    import re
    if not re.match(r"\s*(?:SELECT|WITH)\b",query,re.I):raise ValueError("Only one SELECT or WITH query is allowed.")
    result_shape(spec["expected"])
    return spec

def success(step):
    return step["returncode"]==0 and not step["timeout"] and not step["output_incomplete"]

def run(spec):
    spec=validate(spec)
    q.check_dependencies()
    payload=dump({"setup":spec["setup"],"query":spec["query"]}).encode("utf-8")
    result={"status":"sandbox_unavailable","input_sha256":hashlib.sha256(payload).hexdigest(),"steps":[]}
    with tempfile.TemporaryDirectory(prefix="glimmer-sql-") as name:
        work=pathlib.Path(name)
        (work/"input.json").write_bytes(payload)
        (work/"run.py").write_text(RUNNER,encoding="utf-8")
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

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-test",action="store_true",required=True)
    parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(200001)
        if len(raw)>200000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode("utf-8")))
        print(dump(result));return 0 if result["status"]=="tests_pass" else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("SQL QA unavailable or refused; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
