"""Small safe human terminal presentation; JSON consumers stay unchanged."""
import math,os,re,sys

CONTROL=re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]+")
EFFORT={"low":"rápido","medium":"equilibrado","high":"profundo","xhigh":"máximo"}
COLORS={"brand":"1;38;2;118;225;191","info":"38;2;138;183;255","muted":"38;2;158;169;185","warn":"38;2;250;198;115","error":"38;2;235;145;128"}

def safe(value):return CONTROL.sub("",str(value))
def is_human(stdin,stdout,force_json=False):return not force_json and stdin.isatty() and stdout.isatty()

class Terminal:
    def __init__(self,out=None,env=None):
        self.out=out if out is not None else sys.stdout;env=os.environ if env is None else env
        self.color=self.out.isatty() and env.get("TERM","") not in ("","dumb") and "NO_COLOR" not in env
    def line(self,text="",kind=None):
        text=safe(text)
        if self.color and kind in COLORS:text="\x1b["+COLORS[kind]+"m"+text+"\x1b[0m"
        print(text,file=self.out,flush=True)
    def banner(self,model,context):
        self.line("GLIMMER  ·  ASISTENTE LOCAL","brand")
        self.line("Modelo: "+safe(model)+" · contexto: "+str(context),"muted")
        self.line("Plan inteligente activado · /ayuda para opciones · /salir para terminar","info")
    def prompt(self):
        # Plain prompt prevents readline cursor measurement errors.
        return "Tú › "
    def help(self):
        self.line("/planinteligente on/off · automático según la tarea","info")
        self.line("/plan · un plan profundo para el próximo mensaje")
        self.line("/plan salir · cancelar plan individual")
        self.line("/modoplan on/off · planes profundos constantes")
        self.line("/estado · modo actual · /salir · terminar")
    def event(self,event):
        if event.get("phase")=="start":
            self.line("Consulta local "+str(event["call"])+" · "+EFFORT.get(event["effort"],safe(event["effort"])),"muted")
        elif event.get("phase")=="complete":
            msg="Consulta terminada en "+format(event["seconds"],".2f")+" s"
            if "completion_tokens" in event:msg+=" · "+str(event["completion_tokens"])+" tokens declarados por el motor"
            self.line(msg,"muted")
    def result(self,r,elapsed):
        mode={"smart":"inteligente","individual":"individual","constant":"constante","off":"desactivado"}.get(r.get("mode"),"desconocido")
        status=r.get("status")
        if status=="mode":self.line("Modo plan: "+mode,"info");return
        route=r.get("route",{});effort=route.get("effort")
        self.line("GLIMMER  ·  "+mode+(" · "+EFFORT.get(effort,safe(effort)) if effort else ""),"brand")
        if isinstance(r.get("text"),str):self.line(r["text"])
        if isinstance(r.get("plan"),dict):
            plan=r["plan"];self.line("Plan diseñado; no se ha ejecutado.","warn")
            self.line(plan.get("resumen",""))
            for n,x in enumerate(plan.get("pasos",[]),1):
                if not isinstance(x,dict):continue
                self.line(str(n)+". "+safe(x.get("accion","")),"info")
                self.line("   Comprobación: "+safe(x.get("prueba","")),"muted")
            if plan.get("limites"):self.line("Límites: "+safe(plan["limites"]),"warn")
        if status in ("saved","unsaved","ephemeral","stable_design","incomplete_design"):
            captions={"saved":"Conversación guardada","unsaved":"Respuesta no guardada","ephemeral":"Respuesta sin guardar","stable_design":"Diseño estable según la revisión","incomplete_design":"Diseño incompleto"}
            self.line(captions[status],"warn" if status in ("unsaved","incomplete_design") else "muted")
            if status in ("stable_design","incomplete_design") and r.get("storage") in ("saved","unsaved","ephemeral"):
                self.line("Almacenamiento: "+{"saved":"guardado","unsaved":"no verificado","ephemeral":"sin guardar"}[r["storage"]],"muted")
        elif status is not None:
            notices={"external_evidence_required":"Hace falta información externa verificada. Proporciona las fuentes.",
                     "clarification_required":"Necesito un objetivo y resultado concretos.",
                     "blocked":"Solicitud posiblemente sensible; no se ha consultado el modelo.",
                     "unknown_command":"Comando no reconocido. Escribe /ayuda."}
            self.line(notices.get(status,"Estado: "+safe(status)),"warn")
        if r.get("note"):self.line(r["note"],"warn")
        if isinstance(elapsed,(int,float)) and math.isfinite(elapsed) and elapsed>=0:self.line("Tiempo total: "+format(elapsed,".2f")+" s","muted")
