"""Portable conversational entry point with session-local adaptive planning modes."""
import argparse
import json
import sys
import time
from . import planner,smart_router,terminal_view,owner_notes,context_memory
from .chat import chat
from .cli import LocalModel,bounded_input,design_plan
from .session_store import Store,session_id

class Modes:
    def __init__(self):
        self.mode="smart"
        self.return_mode="smart"
    def command(self,text):
        q=" ".join(text.casefold().split())
        for original,target in (("planinteligente","smart"),("modoplan","constant")):
            action=planner.plan_mode_command(q,original)
            if action is not None:
                if action=="status":return self.mode
                if target=="smart":self.mode="smart" if action=="on" else "off"
                elif action=="toggle":self.mode="smart" if self.mode=="constant" else "constant"
                else:self.mode="constant" if action=="on" else "smart"
                return self.mode
        if q in ("/plan","/plan on","/plan activar"):
            if self.mode!="individual":self.return_mode=self.mode
            self.mode="individual";return self.mode
        if q in ("/plan off","/plan salir","/plan desactivar"):
            if self.mode=="individual":self.mode=self.return_mode
            return self.mode
        if q=="/estado":return self.mode
        return None
    def consume(self):
        mode=self.mode
        if mode=="individual":self.mode=self.return_mode
        return mode

def turn(factory,modes,prompt,store=None,sid=None,*,planner_func=design_plan):
    prompt=planner.plan_text(prompt,12000,"prompt")
    if sid is not None and store is None:raise ValueError("Explicit session store required.")
    command=modes.command(prompt)
    if command is not None:return {"status":"mode","mode":command,"session":sid},0
    if prompt.startswith("/"):return {"status":"unknown_command","mode":modes.mode,"session":sid},2
    mode=modes.consume()
    route=smart_router.classify(prompt,mode)
    if route["kind"] not in ("plan","direct"):
        return {"status":route["kind"],"route":route,"session":sid,"mode":mode},3
    if route["kind"]=="direct":
        result,rc=chat(factory(1),prompt,store,sid,effort=route["effort"])
        return {**result,"route":route,"mode":mode},rc
    if len(prompt)>2000:
        return {"status":"clarification_required","route":route,"session":sid,"mode":mode,"note":"Provide a concise self-contained planning objective (maximum 2,000 characters)."},3
    prior=store.get(session_id(sid))["messages"] if sid is not None else []
    # The plan is scoped to the explicit current objective. Do not silently
    # infer actions or authority from previous messages, and never execute it.
    result,rc=planner_func(factory(min(40,route["rounds"]*3+3)),prompt,route["rounds"],route["effort"],route["depth"])
    record=None
    if store is not None:
        pair=[{"role":"user","content":prompt},{"role":"assistant","content":json.dumps(result,ensure_ascii=False)}]
        try:record=store.create(pair) if sid is None else store.append(sid,pair,len(prior))
        except (ValueError,OSError,UnicodeError,TypeError):
            return {**result,"storage":"unsaved","session":sid,"route":route,"mode":mode},3
    return {**result,"storage":"saved" if record else "ephemeral","session":record["id"] if record else sid,"route":route,"mode":mode},rc

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prompt",nargs="?")
    parser.add_argument("--interactive",action="store_true")
    parser.add_argument("--json",action="store_true",help="Keep machine-readable JSON even in an interactive terminal.")
    parser.add_argument("--store");parser.add_argument("--session")
    parser.add_argument("--notes-store",help="Optional explicitly initialized private owner-note store (interactive only).")
    parser.add_argument("--endpoint",required=True);parser.add_argument("--model",required=True)
    parser.add_argument("--context",type=int,default=32768);parser.add_argument("--max-tokens",type=int,default=4096)
    parser.add_argument("--auth-env");parser.add_argument("--reasoning",action="store_true")
    parser.add_argument("--seconds",type=int,default=180)
    args=parser.parse_args()
    modes=Modes()
    try:
        if not 1<=args.seconds<=1800:raise ValueError("Invalid per-turn time limit.")
        if args.interactive and args.prompt is not None:raise ValueError("Interactive mode reads one prompt per line.")
        store=Store(args.store) if args.store else None;sid=args.session
        if args.notes_store and not args.interactive:raise ValueError("Owner-note commands require interactive mode.")
        notes=owner_notes.NoteCommands(owner_notes.Notes(args.notes_store)) if args.notes_store else None
        if notes is not None:notes.store.status()
        human=args.interactive and terminal_view.is_human(sys.stdin,sys.stdout,args.json)
        ui=terminal_view.Terminal() if human else None
        def factory(calls):
            args.calls=calls
            model=LocalModel(args)
            if ui is not None:model.progress=ui.event
            return model
        if not args.interactive:
            result,rc=turn(factory,modes,args.prompt if args.prompt is not None else bounded_input(16000),store,sid)
            print(json.dumps(result,ensure_ascii=False));return rc
        if ui is not None:ui.banner(args.model,args.context)
        lines=iter(sys.stdin)
        while True:
            try:line=input(ui.prompt()) if ui is not None else next(lines)
            except (EOFError,StopIteration):return 0
            except KeyboardInterrupt:return 130
            line=line.rstrip("\r\n")
            if line.casefold().strip()=="/salir":return 0
            if line.casefold().strip()=="/ayuda":
                if ui is not None:ui.help()
                else:print("Plan inteligente por defecto (smart). /planinteligente on/off; /plan activa solo el próximo prompt; /plan salir cancela; /modoplan on/off plan constante; /estado; /salir.",flush=True)
                if notes is not None:
                    if ui is not None:ui.line(owner_notes.NOTE_HELP,"muted")
                    else:print(owner_notes.NOTE_HELP,flush=True)
                continue
            if not line.strip():continue
            try:
                started=time.monotonic()
                result=notes.handle(line,factory,context_memory.validated_profile(args)) if notes is not None else None
                if result is None:result,rc=turn(factory,modes,line,store,sid)
                if result.get("session"):sid=result["session"]
                if ui is not None:ui.result(result,time.monotonic()-started)
                else:print(json.dumps(result,ensure_ascii=False),flush=True)
            except (ValueError,OSError,RuntimeError,TimeoutError,TypeError,UnicodeError,KeyError):
                if ui is not None:ui.line("Solicitud rechazada o incompleta; no se afirma ninguna acción.","error")
                else:print(json.dumps({"status":"refused","mode":modes.mode,"session":sid}),flush=True)
        return 0
    except (ValueError,OSError,RuntimeError,TimeoutError,TypeError,UnicodeError,KeyError):
        print("Assistant request refused; no action executed.",file=sys.stderr);return 2

if __name__=="__main__":
    sys.exit(main())
