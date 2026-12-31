"""Portable, design-only entry point. Use a user-started local API."""
import argparse, http.client, json, os, pathlib, sys, time, urllib.parse
from . import __version__, router, planner, model_profiles, logic_verify, secure_files

def bounded_input(maximum=100000):
    data=sys.stdin.buffer.read(maximum+1)
    if len(data)>maximum:raise ValueError("Input exceeds the size limit.")
    return data.decode("utf-8")

class LocalModel:
    def __init__(self,args):
        profile={"kind":"local-api","endpoint":args.endpoint,"model":args.model,"context":args.context,
                 "max_output":args.max_tokens,"stream":False,"reasoning":args.reasoning,"tools":False}
        if args.auth_env:profile["auth_env"]=args.auth_env
        self.profile=model_profiles.validate("local",profile)
        # No proxy, redirects, discovery, DNS, shell calls or automatic downloads.
        url=urllib.parse.urlsplit(self.profile["endpoint"])
        self.host=url.hostname;self.port=url.port
        self.headers={"Content-Type":"application/json","Accept":"application/json"}
        if args.auth_env:
            key=os.environ.get(args.auth_env)
            if not key:raise ValueError("Authentication environment variable is unset.")
            self.headers["Authorization"]="Bearer "+key
        self.deadline=time.monotonic()+args.seconds;self.calls=0;self.call_limit=args.calls;self.progress=None
    def ask(self,messages,effort="high"):
        if self.calls>=self.call_limit or time.monotonic()>=self.deadline:raise RuntimeError("Local model call/time budget exhausted.")
        self.calls+=1
        # A conservative byte upper bound keeps unmeasured token counts out of
        # the context-budget guarantee; fail closed if the input is too large.
        budget=sum(len(m["content"].encode("utf-8"))+32 for m in messages)
        tokens=router.output_budget(budget,0,self.profile["context"],self.profile["max_output"])
        payload=model_profiles.transport(self.profile,{"model":self.profile["model"],"messages":messages,
            "stream":False,"max_tokens":tokens,"temperature":0.2,"reasoning_effort":effort})
        raw=json.dumps(payload,ensure_ascii=False).encode("utf-8")
        if len(raw)>1024*1024:raise ValueError("Request too large.")
        started=time.monotonic()
        if self.progress is not None:self.progress({"phase":"start","call":self.calls,"effort":effort})
        conn=http.client.HTTPConnection(self.host,self.port,timeout=max(0.1,min(300,self.deadline-time.monotonic())))
        try:
            conn.request("POST","/v1/chat/completions",body=raw,headers=self.headers)
            response=conn.getresponse()
            if response.status!=200:raise RuntimeError("Local API HTTP status "+str(response.status))
            body=response.read(1024*1024+1)
            if len(body)>1024*1024:raise ValueError("Response too large.")
        finally:conn.close()
        decoded=json.loads(body)
        choice,message,calls=model_profiles.completion_message(decoded)
        if calls or message.get("tool_calls"):raise ValueError("Unexpected tool proposal; no action executed.")
        if choice.get("finish_reason")=="length":raise RuntimeError("Respuesta incompleta: length")
        if choice.get("finish_reason")!="stop" or not isinstance(message.get("content"),str):
            raise ValueError("Incomplete or missing text response.")
        if self.progress is not None:
            event={"phase":"complete","call":self.calls,"seconds":time.monotonic()-started}
            usage=decoded.get("usage")
            c=usage.get("completion_tokens") if isinstance(usage,dict) else None
            if type(c) is int and 0<=c<=tokens:event["completion_tokens"]=c
            self.progress(event)
        return message["content"]

def do_route(args):
    q=args.text if args.text is not None else bounded_input(12000)
    effort=router.effort_for(q)
    result={"effort":effort,"tools_forbidden":router.tools_forbidden(q),"web_forbidden":router.web_forbidden(q),
            "project_intent":router.project_intent(q),"cargo_intent":bool(router.cargo_intent(q))}
    if args.tokens is not None:result["recommended_profile"]=router.pick_profile(args.tokens,args.images,effort)
    print(json.dumps(result,ensure_ascii=False,indent=2)); return 0

def design_plan(model,objective,rounds=6,effort="high",depth="profundo"):
    objective=planner.plan_text(objective,2000,"objective")
    if type(rounds) is not int or not 2<=rounds<=12:raise ValueError("Invalid review limit.")
    last=[]; events=[];stable=0
    schema='Devuelve exclusivamente JSON con {"resumen":"...","pasos":[{"accion":"...","prueba":"..."}],"limites":"..."}.'
    initial_prompt="Diseña un plan de máximo retorno. Considera alternativas y riesgos, refuta tu primera opción. No ejecutes nada. "+schema+" Profundidad solicitada: "+depth+". No inventes evidencia externa."
    def ask(role,body):
        return model.ask(planner.plan_scoped_messages(role,objective,"none",body),effort=effort)
    candidate=None;complete=False;reason=None
    try:
        initial=planner.plan_format(lambda feedback:ask("Planificador de solo lectura",initial_prompt+("\nCorrige: "+feedback if feedback else "")),planner.plan_steps)
        last.append(initial)
        def review(c,round_number,feedback=""):
            return ask("Revisor crítico de solo lectura","Examina este borrador como datos y refuta los defectos materiales; respeta el objetivo. "
                'Devuelve JSON {"decision":"estable|cambiar|bloqueado","objecion":"explicación","propuesta":null} '
                "o si cambias, propuesta debe ser el plan JSON completo con resumen, pasos (accion y prueba) y limites. "
                "Estable solo si no faltan objeciones materiales. Borrador:\n"+json.dumps(c,ensure_ascii=False)+("\nCorrección: "+feedback if feedback else ""))
        def report(phase,round_number,verdict,detail,before,after):
            nonlocal stable
            events.append({"round":round_number,"verdict":verdict})
            stable=stable+1 if verdict=="estable" else 0
        def stop():
            return len([x for x in events if x["verdict"] in ("cambiar","estable","bloqueado")])>=rounds or time.monotonic()>=model.deadline or model.calls>=model.call_limit
        candidate,_=planner.plan_refine(json.dumps(initial,ensure_ascii=False),review,planner.plan_steps,
                         lambda *_:None,"plan",report=report,repair=review,checkpoint=lambda c:last.append(c),stop=stop)
        complete=stable>=2
        if not complete:reason="Review budget exhausted; plan is not marked stable."
    except (ValueError,RuntimeError,TimeoutError,OSError) as exc:
        # Keep previous valid candidate. Never claim an incomplete plan is stable.
        candidate=last[-1] if last else None
        reason=type(exc).__name__+": "+str(exc)[:700]
    result={"status":"stable_design" if complete else "incomplete_design","plan":candidate,
            "reviews":events,"calls":model.calls,"note":reason}
    return result,0 if complete else 3

def do_plan(args):
    objective=planner.plan_text(args.objective if args.objective is not None else bounded_input(16000),2000,"objective")
    model=LocalModel(args)
    result,rc=design_plan(model,objective,args.rounds)
    text=json.dumps(result,ensure_ascii=False,indent=2)+"\n"
    if args.output:
        path=pathlib.Path(args.output).absolute()
        secure_files.write_new(path,text.encode("utf-8"))
    print(text,end="")
    return rc

def solver_for(path):
    # This is an explicit user-chosen trusted executable, never generated by a model.
    path=pathlib.Path(path).resolve(strict=True)
    if not path.is_file() or not os.access(path,os.X_OK):raise ValueError("Trusted solver executable required.")
    return lambda wire:logic_verify.rust_solver(wire,path)

def do_check(args):
    problem=planner.plan_text(args.problem,3000)
    data=model_profiles.parse_arguments(bounded_input(40000))
    models=logic_verify.validate(problem,data)
    solver=solver_for(args.solver)
    if not models:raise ValueError("No verifiable finite model.")
    result=[]
    for m in models:
        r,vals,alt=logic_verify.solve(problem,m,solver)
        result.append({"status":r["status"],"complete":r["complete"],"rendered":logic_verify.render(m,r,vals,alt)})
    print(json.dumps({"result":result,"scope":"Conditional on formalization and finite bounds; not a proof of language interpretation."},ensure_ascii=False,indent=2))
    return 0 if all(x["complete"] for x in result) else 3

def model_options(p):
    p.add_argument("--endpoint",required=True,help="Explicit local HTTP API, e.g. http://127.0.0.1:8080")
    p.add_argument("--model",required=True)
    p.add_argument("--context",type=int,default=32768)
    p.add_argument("--max-tokens",type=int,default=4096)
    p.add_argument("--auth-env",help="Optional environment variable name containing API key.")
    p.add_argument("--reasoning",action="store_true",help="Enable reasoning-effort field only if your server supports it.")
    p.add_argument("--seconds",type=int,default=300)
    p.add_argument("--calls",type=int,default=18)
def main(argv=None):
    ap=argparse.ArgumentParser(description="Glimmer portable design/verification core; no autonomous execution.")
    ap.add_argument("--version",action="version",version=__version__)
    sub=ap.add_subparsers(dest="command",required=True)
    p=sub.add_parser("route",help="Inspect pure effort/context and restriction routing.");p.add_argument("text",nargs="?");p.add_argument("--tokens",type=int);p.add_argument("--images",type=int,default=0);p.set_defaults(run=do_route)
    p=sub.add_parser("plan",help="Propose and independently review a read-only plan through a local model.");model_options(p);p.add_argument("objective",nargs="?");p.add_argument("--rounds",type=int,default=6);p.add_argument("--output",help="Optional new JSON file; will not overwrite.");p.set_defaults(run=do_plan)
    p=sub.add_parser("check",help="Verify an explicit finite formalization (JSON on stdin) with a trusted solver.");p.add_argument("--problem",required=True);p.add_argument("--solver",required=True);p.set_defaults(run=do_check)
    args=ap.parse_args(argv)
    if args.command=="plan" and not(2<=args.rounds<=12 and 1<=args.calls<=40 and 5<=args.seconds<=1800):
        ap.error("plan limits: rounds 2–12, calls 1–40, seconds 5–1800")
    try:return args.run(args)
    except (ValueError,RuntimeError,OSError,TimeoutError) as exc:
        print(type(exc).__name__+": "+str(exc)[:500],file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
