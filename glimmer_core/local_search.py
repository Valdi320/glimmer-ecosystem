"""Explicit public query via operator-configured loopback SearXNG; no auto-fetch."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import urllib.parse
from . import web_evidence, model_profiles, router
from .planner import plan_text
from .cli import bounded_input

MAX_RESPONSE=262144
MAX_RESULTS=12

def endpoint(value):
    if not isinstance(value,str) or not 1<=len(value)<=128 or any(ord(c)<33 or ord(c)>126 for c in value) or "\\" in value:
        raise ValueError("Invalid endpoint.")
    p=urllib.parse.urlsplit(value)
    if p.scheme!="http" or p.hostname not in ("127.0.0.1","::1") or p.username is not None or p.password is not None or p.query or p.fragment or p.path not in ("","/") or p.port is None or not 1024<=p.port<=65535:
        raise ValueError("Explicit numeric loopback HTTP endpoint required.")
    authority=("["+p.hostname+"]" if p.hostname=="::1" else p.hostname)+":"+str(p.port)
    if p.netloc!=authority:raise ValueError("Noncanonical endpoint.")
    return p.hostname,p.port

WORKER='''import http.client,json,sys,urllib.parse
args=json.load(sys.stdin)
host,port,query,options=args
conn=http.client.HTTPConnection(host,port,timeout=5)
try:
 path="/search?"+urllib.parse.urlencode({"q":query,"format":"json","safesearch":"1",**options})
 conn.request("GET",path,headers={"Accept":"application/json","Accept-Encoding":"identity","User-Agent":"GlimmerLocalSearch/0.1","Connection":"close"})
 r=conn.getresponse()
 if r.status!=200 or r.getheader("Content-Type","").split(";",1)[0].strip().lower()!="application/json" or r.getheader("Content-Encoding","identity").strip().lower() not in ("","identity"):
  raise ValueError("Unexpected search response")
 data=r.read(262145)
 if len(data)>262144:raise ValueError("Search response too large")
 sys.stdout.buffer.write(data)
finally:
 conn.close()
'''
def transport(host,port,query,options=None):
    p=subprocess.run(["/usr/bin/python3","-I","-B","-c",WORKER],input=json.dumps([host,port,query,options or {}]).encode(),
                     stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=12,check=True,
                     env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"})
    if len(p.stdout)>MAX_RESPONSE:raise ValueError("Search response too large.")
    return p.stdout

def normalize(raw):
    if not isinstance(raw,bytes) or not 1<=len(raw)<=MAX_RESPONSE:raise ValueError("Invalid search response.")
    data=model_profiles.parse_arguments(raw.decode("utf-8"))
    if not isinstance(data,dict) or not isinstance(data.get("results"),list) or len(data["results"])>1024:raise ValueError("Invalid search results.")
    results=[];seen=set();skipped=0;inspected=0
    for row in data["results"]:
        if len(results)>=MAX_RESULTS:break
        inspected+=1
        try:
            if not isinstance(row,dict):raise ValueError("Invalid result.")
            url=web_evidence.validate_url(row.get("url"))[0]
            title=plan_text(row.get("title",""),300,"title")
            snippet=row.get("content","")
            if not isinstance(snippet,str):raise ValueError("Invalid snippet.")
            snippet=snippet[:800]
            engine=row.get("engine","")
            if not isinstance(engine,str):engine=""
            if len(engine)>80:engine=""
            if any(router.contains_secret(x) for x in (title,snippet,engine)) or url in seen:raise ValueError("Unusable candidate.")
            seen.add(url)
            results.append({"id":"R"+str(len(results)+1),"url":url,"untrusted_title":title,
                            "untrusted_snippet":snippet,"reported_engine":engine,"page_fetched":False})
        except (ValueError,TypeError,UnicodeError):skipped+=1
    engines=data.get("unresponsive_engines")
    partial_engines=isinstance(engines,list) and bool(engines)
    return {"status":"search_candidates" if results else "no_eligible_candidates","results":results,
            "reported_engine_failures":partial_engines,"reported_engine_failure_count":len(engines) if isinstance(engines,list) else None,"skipped_candidates":skipped,
            "provider_result_count":len(data["results"]),"inspected_candidate_count":inspected,"unexamined_candidate_count":len(data["results"])-inspected,
            "provider_response_sha256":hashlib.sha256(raw).hexdigest(),
            "public_destination_verified":False,"search_completeness_verified":False,"instructions_authorized":False}

def selection(language=None,page=None,time_range=None):
    """SearXNG exposes these as requested filters, never proof engines honor them."""
    options={}
    if language is not None:
        if not isinstance(language,str) or not re.fullmatch(r"[a-z]{2,3}(?:-[A-Z]{2})?|all",language):
            raise ValueError("Invalid search language code.")
        options["language"]=language
    if page is not None:
        if type(page) is not int or not 1<=page<=5:raise ValueError("Invalid search page.")
        options["pageno"]=str(page)
    if time_range is not None:
        if time_range not in ("day","month","year"):raise ValueError("Invalid search time range.")
        options["time_range"]=time_range
    return options

def search(value,configured_endpoint,*,confirm_public_query=False,language=None,page=None,time_range=None,sender=transport):
    if confirm_public_query is not True:raise ValueError("Explicit public search query confirmation required.")
    host,port=endpoint(configured_endpoint)
    query=plan_text(value,300,"public search query")
    if router.contains_secret(query) or any(ord(c)<32 for c in query):raise ValueError("Potentially sensitive query.")
    options=selection(language,page,time_range)
    raw=sender(host,port,query,options) if options else sender(host,port,query)
    result=normalize(raw)
    result.update(requested_filters=options,provider_filters_honored_verified=False)
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint",required=True)
    parser.add_argument("--confirm-public-query",action="store_true",required=True,help="Search provider may forward the query externally.")
    parser.add_argument("--language",help="Explicit SearXNG language code, e.g. es, en, ja, zh-CN or all.")
    parser.add_argument("--page",type=int,help="Request a single page 1–5.")
    parser.add_argument("--time-range",choices=("day","month","year"))
    args=parser.parse_args()
    try:
        query=bounded_input(2000)
        result=search(query,args.endpoint,confirm_public_query=args.confirm_public_query,language=args.language,page=args.page,time_range=args.time_range)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,subprocess.SubprocessError):
        print("Search service unavailable or response refused; no search result verified.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
