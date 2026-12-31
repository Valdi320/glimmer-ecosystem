import json
import pathlib
import tempfile
import time
import unittest
from glimmer_core import assistant,smart_router,cli
from glimmer_core.session_store import Store

class Fake:
    def __init__(self,answers):
        self.answers=list(answers);self.calls=0;self.call_limit=40;self.deadline=time.monotonic()+60
        self.efforts=[]
    def ask(self,messages,effort):
        self.calls+=1;self.efforts.append(effort)
        return self.answers.pop(0)

PLAN={"resumen":"Fictional design","pasos":[{"accion":"Design rules","prueba":"Verify independently"}],"limites":"No execution."}
STABLE=json.dumps({"decision":"estable","objecion":"No material objection.","propuesta":None})

class SmartPlanTest(unittest.TestCase):
    def test_default_and_exit(self):
        m=assistant.Modes();self.assertEqual(m.mode,"smart")
        self.assertEqual(m.command("/planinteligente off"),"off")
        self.assertEqual(m.command("/plan"),"individual")
        self.assertEqual(m.consume(),"individual");self.assertEqual(m.mode,"off")
        self.assertEqual(m.command("/planinteligente on"),"smart")
        self.assertEqual(assistant.Modes().mode,"smart")
    def test_constant_and_individual(self):
        m=assistant.Modes();m.command("/modoplan on")
        self.assertEqual(m.consume(),"constant");self.assertEqual(m.consume(),"constant")
        m.command("/plan");self.assertEqual(m.consume(),"individual");self.assertEqual(m.mode,"constant")
        m.command("/modoplan off");self.assertEqual(m.mode,"smart")
        m.command("/plan");m.command("/plan salir");self.assertEqual(m.mode,"smart")
    def test_routing(self):
        self.assertEqual(smart_router.classify("Corrige la ortografía de este texto.")["kind"],"direct")
        self.assertEqual(smart_router.classify("Añade validación a esta función.")["depth"],"breve")
        self.assertEqual(smart_router.classify("Añade validación a esta función.")["effort"],"medium")
        self.assertEqual(smart_router.classify("Diseña la arquitectura de un proyecto nuevo.")["depth"],"profundo")
        self.assertEqual(smart_router.classify("Build a new database architecture.")["depth"],"profundo")
        self.assertEqual(smart_router.classify("Create a small utility.")["depth"],"focalizado")
        self.assertEqual(smart_router.classify("Diseña la arquitectura de un proyecto nuevo.","off")["kind"],"direct")
        self.assertEqual(smart_router.classify("Hola","constant")["depth"],"profundo")
    def test_external_and_ambiguity(self):
        self.assertEqual(smart_router.classify("Busca por internet la última versión de Rust.")["kind"],"external_evidence_required")
        self.assertEqual(smart_router.classify("Mejora el sistema.")["kind"],"clarification_required")
    def test_no_model_for_blocker(self):
        def factory(calls):raise AssertionError("Unexpected call")
        r,rc=assistant.turn(factory,assistant.Modes(),"Busca por internet la última versión de Rust.")
        self.assertEqual(rc,3);self.assertEqual(r["status"],"external_evidence_required")
    def test_direct_and_plan_save_single_session(self):
        with tempfile.TemporaryDirectory() as name:
            store=Store(pathlib.Path(name)/"store");store.initialize()
            reply=Fake(["Direct answer"])
            r,rc=assistant.turn(lambda n:reply,assistant.Modes(),"¿Qué es una función?",store)
            self.assertEqual(rc,0)
            sid=r["session"]
            model=Fake([json.dumps(PLAN),STABLE,STABLE])
            p,rc=assistant.turn(lambda n:model,assistant.Modes(),"Diseña la arquitectura de un proyecto nuevo.",store,sid)
            self.assertEqual(rc,0);self.assertEqual(p["status"],"stable_design")
            self.assertEqual(p["session"],sid);self.assertEqual(len(store.get(sid)["messages"]),4)
            self.assertEqual(model.calls,3);self.assertEqual(model.efforts,["xhigh"]*3)
    def test_individual_consumed_once(self):
        mode=assistant.Modes();mode.command("/plan")
        model=Fake([json.dumps(PLAN),STABLE,STABLE])
        r,rc=assistant.turn(lambda n:model,mode,"Una tarea.");
        self.assertEqual(r["route"]["depth"],"profundo");self.assertEqual(mode.mode,"smart")
        r,rc=assistant.turn(lambda n:Fake(["Direct answer"]),mode,"Hola")
        self.assertEqual(r["route"]["kind"],"direct")
    def test_incomplete_preserves_last(self):
        model=Fake([json.dumps(PLAN),json.dumps({"decision":"bloqueado","objecion":"Missing evidence","propuesta":None})])
        r,rc=cli.design_plan(model,"Fictional plan",2)
        self.assertEqual(rc,3);self.assertEqual(r["plan"],PLAN)
    def test_mode_commands_no_model(self):
        fake=lambda n:(_ for _ in ()).throw(AssertionError())
        mode=assistant.Modes();r,rc=assistant.turn(fake,mode,"/modoplan on");self.assertEqual(r["mode"],"constant")
        r,rc=assistant.turn(fake,mode,"/modoplan off");self.assertEqual(r["mode"],"smart")
