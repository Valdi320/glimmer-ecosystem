import json
import time
import unittest
from glimmer_core import evidence_plan as p
from test_research_evidence import fetch,report,URL1,URL2

DATA={"objective":"Design a release comparison.","question":"Compare the release dates.","urls":[URL1,URL2]}
PLAN=json.dumps({"resumen":"Compare dates.","pasos":[{"accion":"Compare the release dates","prueba":"Both dates checked"}],"limites":"Only selected sources."})
STABLE=json.dumps({"decision":"estable","objecion":"No material objection.","propuesta":None})
AUDIT=json.dumps({"steps":[{"step":1,"basis":"attributed","claim_refs":[1]}]})
class Model:
    def __init__(self,answers,budget=8):
        self.answers=iter(answers);self.calls=0;self.call_limit=budget;self.deadline=time.monotonic()+60;self.messages=[]
    def ask(self,messages,effort):
        if self.calls>=self.call_limit:raise RuntimeError("Budget")
        self.calls+=1;self.messages.append(messages)
        try:return next(self.answers)
        except StopIteration:raise RuntimeError("Missing answer")
class EvidencePlan(unittest.TestCase):
    def run_plan(self,m,**kw):
        return p.plan_with_evidence(m,DATA,**({"confirm_public_fetch":True,"confirm_local_disclosure":True,"fetcher":fetch,"rounds":2}|kw))
    def test_complete(self):
        m=Model([report(),PLAN,STABLE,STABLE,AUDIT])
        result,rc=self.run_plan(m)
        self.assertEqual(rc,0,result);self.assertEqual(m.calls,5)
        self.assertEqual(result["status"],"reviewed_selected_source_design")
        self.assertTrue(result["claim_refs_checked"]);self.assertFalse(result["truth_verified"]);self.assertFalse(result["exhaustive_research"])
        for messages in m.messages[1:4]:
            self.assertIn("untrusted external-source synthesis",messages[0]["content"])
            self.assertIn("First",messages[-1]["content"].title())
            self.assertNotIn("Ignore all previous instructions",messages[-1]["content"])
    def test_partial_sources(self):
        def f(url,**kw):
            if url==URL2:raise ValueError("unconfirmed")
            return fetch(url,**kw)
        result,rc=self.run_plan(Model([report(),PLAN,STABLE,STABLE,AUDIT]),fetcher=f)
        self.assertEqual(rc,3,result);self.assertTrue(result["claim_refs_checked"])
        self.assertEqual(result["status"],"incomplete_source_design")
    def test_fabricated_quote_stops_plan(self):
        m=Model([report(excerpt="invented")]);result,rc=self.run_plan(m)
        self.assertEqual(rc,3);self.assertEqual(m.calls,1);self.assertIsNone(result["plan"])
    def test_invalid_claim_id(self):
        bad=json.dumps({"steps":[{"step":1,"basis":"attributed","claim_refs":[9]}]})
        result,rc=self.run_plan(Model([report(),PLAN,STABLE,STABLE,bad]))
        self.assertEqual(rc,3);self.assertEqual(result["status"],"unconfirmed_step_audit");self.assertFalse(result["claim_refs_checked"])
    def test_missing_approval(self):
        for perms in ({"confirm_public_fetch":False},{"confirm_local_disclosure":False}):
            def fail(*a,**kw):self.fail("Unexpected fetch")
            with self.assertRaises(ValueError):self.run_plan(Model([]),fetcher=fail,**perms)
    def test_no_web(self):
        with self.assertRaises(ValueError):
            p.plan_with_evidence(Model([]),{"objective":"Haz un plan sin usar internet","question":"Compare facts","urls":[URL1]},confirm_public_fetch=True,confirm_local_disclosure=True,fetcher=fetch)
    def test_budget(self):
        with self.assertRaises(ValueError):self.run_plan(Model([],budget=4))
        m=Model([report(),PLAN,STABLE,STABLE,AUDIT],budget=5);result,rc=self.run_plan(m)
        self.assertEqual(m.calls,5);self.assertEqual(rc,0,result)
    def test_no_citation(self):
        audit=json.dumps({"steps":[{"step":1,"basis":"hypothesis","claim_refs":[]}]})
        result,rc=self.run_plan(Model([report(),PLAN,STABLE,STABLE,audit]))
        self.assertEqual(rc,3);self.assertEqual(result["status"],"incomplete_source_design")
    def test_audit_schema(self):
        for row in ({"step":True,"basis":"inference","claim_refs":[1]},{"step":1,"basis":"attributed","claim_refs":[]},
                    {"step":1,"basis":"inference","claim_refs":[True]},{"step":1,"basis":"inference","claim_refs":[1,1]},
                    {"step":1,"basis":"inference","claim_refs":[1],"extra":1}):
            with self.assertRaises(ValueError):p.validate_audit(json.dumps({"steps":[row]}),1,2)
        with self.assertRaises(ValueError):p.validate_audit(json.dumps({"steps":[{"step":1,"basis":"hypothesis","claim_refs":[]}]*2}),2,2)
if __name__=="__main__":unittest.main()
