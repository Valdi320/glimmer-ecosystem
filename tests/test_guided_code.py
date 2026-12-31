import copy
import hashlib
import json
import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import guided_code as g,languages,code_qa

def candidate(source="print(6)",lang="python",**extra):
    return json.dumps(dict(language=lang,source=source,explanation="Fictional candidate.",**extra))
def step(phase,rc=0,out="",timeout=False,trunc=False):
    return {"phase":phase,"returncode":rc,"timeout":timeout,"output_incomplete":trunc,"output":out}
class Fake:
    def __init__(self,*responses):self.responses=list(responses);self.requests=[]
    def ask(self,messages,effort):
        self.requests.append(copy.deepcopy(messages))
        response=self.responses.pop(0)
        return response() if callable(response) else response

def receipt(spec,*,status="tests_pass",outputs=None):
    source_sha=hashlib.sha256(spec["source"].encode()).hexdigest()
    pre=step("sandbox_preflight",out="GLIMMER_SANDBOX_OK\n")
    if status=="sandbox_unavailable":return {"status":status,"source_sha256":source_sha,"steps":[step("sandbox_preflight",1,"denied")]}
    if status=="compile_error_or_infrastructure_failure":return {"status":status,"source_sha256":source_sha,"steps":[pre,step("compile",1,"SyntaxError: fictional")],"cases":[]}
    phases=[pre,step("compile")];cases=[]
    if spec["mode"]=="test":
        out=outputs if outputs is not None else [x["expected_stdout"] for x in spec["cases"]]
        for i,(actual,oracle) in enumerate(zip(out,spec["cases"]),1):
            phases.append(step("case_"+str(i),out=actual))
            cases.append({"case":i,"passed":actual==oracle["expected_stdout"]})
        status="tests_pass" if all(c["passed"] for c in cases) else "test_failure_or_infrastructure_failure"
    else:status="compile_pass"
    return {"status":status,"source_sha256":source_sha,"steps":phases,"cases":cases}

class Workflow(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.registry=languages.Registry(pathlib.Path(self.temp.name)/"guides")
        self.registry.initialize()
        self.sha=self.registry.enable("python")["sha256"]
        self.request={"objective":"Return twice the supplied integer.","cases":[{"stdin":"3\n","expected_stdout":"6\n"}]}
        self.qa_calls=[]
    def tearDown(self):self.temp.cleanup()
    def runner(self,spec,**kw):
        self.qa_calls.append(copy.deepcopy(spec))
        return receipt(spec)
    def run_flow(self,model,**kw):
        params={"qa_mode":"test","approve_qa":True,"qa_runner":self.runner}
        params.update(kw)
        return g.workflow(model,self.registry,"python",self.sha,self.request,**params)
    def test_explicit_guide_digest(self):
        fake=Fake()
        with self.assertRaises(ValueError):g.workflow(fake,self.registry,"python","0"*64,self.request)
        self.registry.disable("python")
        with self.assertRaises(ValueError):self.run_flow(fake)
        self.assertFalse(fake.requests)
    def test_independent_approval_and_oracle(self):
        fake=Fake()
        with self.assertRaises(ValueError):self.run_flow(fake,approve_qa=False)
        self.request["cases"]=[]
        with self.assertRaises(ValueError):self.run_flow(fake)
        self.assertFalse(fake.requests);self.assertFalse(self.qa_calls)
    def test_draft_never_runs_qa(self):
        r,rc=self.run_flow(Fake(candidate()),qa_mode="none",approve_qa=False)
        self.assertEqual(rc,0);self.assertEqual(r["status"],"unverified_draft")
        self.assertFalse(self.qa_calls)
    def test_user_oracle_hidden_and_verified(self):
        fake=Fake(candidate())
        self.request={"objective":"Fictional transform","cases":[{"stdin":"HIDDENINPUT","expected_stdout":"HIDDENEXPECTED"}]}
        r,rc=self.run_flow(fake)
        self.assertEqual(rc,0);self.assertEqual(r["status"],"user_cases_pass")
        messages=str(fake.requests)
        self.assertNotIn("HIDDENINPUT",messages);self.assertNotIn("HIDDENEXPECTED",messages)
        self.assertEqual(self.qa_calls[0]["cases"],self.request["cases"])
        self.assertNotIn("HIDDENEXPECTED",str(r))
    def test_model_cannot_supply_cases_or_authorization(self):
        fake=Fake(candidate(cases=[{"stdin":"","expected_stdout":"fake"}],approve_qa=True))
        r,rc=self.run_flow(fake)
        self.assertEqual(rc,3);self.assertFalse(self.qa_calls)
    def test_compile_only_not_behavioral(self):
        self.request={"objective":"Fictional"}
        r,rc=self.run_flow(Fake(candidate()),qa_mode="compile")
        self.assertEqual(rc,0);self.assertEqual(r["status"],"compile_only_pass")
        self.assertEqual(r["oracle_cases"],0)
    def test_other_language_draft_only(self):
        sha=self.registry.enable("blood")["sha256"]
        request={"objective":"Fictional"}
        with self.assertRaises(ValueError):
            g.workflow(Fake(),self.registry,"blood",sha,request,qa_mode="compile",approve_qa=True,qa_runner=self.runner)
        r,rc=g.workflow(Fake(candidate("fictional blood","blood")),self.registry,"blood",sha,request,qa_runner=self.runner)
        self.assertEqual(rc,0);self.assertEqual(r["status"],"unverified_draft")
        self.assertFalse(self.qa_calls)
    def test_rust_requires_explicit_toolchain(self):
        sha=self.registry.enable("rust")["sha256"]
        with self.assertRaises(ValueError):
            g.workflow(Fake(),self.registry,"rust",sha,{"objective":"Fictional"},qa_mode="compile",approve_qa=True,qa_runner=self.runner)
    def test_repair_uses_immutable_user_oracle(self):
        fake=Fake(candidate("print(5)"),candidate("print(6)"))
        def runner(spec,**kw):
            self.qa_calls.append(copy.deepcopy(spec))
            return receipt(spec,outputs=["5\n"] if len(self.qa_calls)==1 else ["6\n"])
        r,rc=self.run_flow(fake,repairs=1,qa_runner=runner)
        self.assertEqual(rc,0);self.assertEqual(len(r["attempts"]),2)
        self.assertEqual(self.qa_calls[0]["cases"],self.qa_calls[1]["cases"])
        self.assertIn("case(s): 1",str(fake.requests[1]))
        self.assertNotIn("expected_stdout",str(fake.requests))
    def test_compile_repair_bounded(self):
        fake=Fake(candidate("broken("),candidate("print(6)"))
        def runner(spec,**kw):
            return receipt(spec,status="compile_error_or_infrastructure_failure" if spec["source"]=="broken(" else "tests_pass")
        r,rc=self.run_flow(fake,repairs=1,qa_runner=runner)
        self.assertEqual(rc,0);self.assertIn("SyntaxError",str(fake.requests[1]))
    def test_sandbox_unavailable_never_retried(self):
        fake=Fake(candidate())
        r,rc=self.run_flow(fake,repairs=2,qa_runner=lambda spec,**kw:receipt(spec,status="sandbox_unavailable"))
        self.assertEqual(rc,3);self.assertEqual(len(fake.requests),1)
    def test_tampered_result_and_false_pass(self):
        for kind in ("digest","oracle"):
            def invalid(spec,**kw):
                r=receipt(spec)
                if kind=="digest":r["source_sha256"]="0"*64
                else:r["steps"][-1]["output"]="incorrect"
                return r
            r,rc=self.run_flow(Fake(candidate()),qa_runner=invalid)
            self.assertEqual(rc,3);self.assertNotEqual(r["status"],"user_cases_pass")
    def test_duplicate_source_refused(self):
        fake=Fake(candidate("print(5)"),candidate("print(5)"))
        r,rc=self.run_flow(fake,repairs=2,qa_runner=lambda spec,**kw:receipt(spec,outputs=["5\n"]))
        self.assertEqual(rc,3);self.assertEqual(len(fake.requests),2)
        self.assertEqual(len(r["attempts"]),1)
    def test_guide_revoked_during_inference(self):
        def revoke():
            self.registry.disable("python")
            return candidate()
        r,rc=self.run_flow(Fake(revoke))
        self.assertEqual(rc,3);self.assertFalse(self.qa_calls)
    def test_insufficient_time_refuses_qa(self):
        r,rc=self.run_flow(Fake(candidate()),seconds=1)
        self.assertEqual(rc,3);self.assertFalse(self.qa_calls)
    def test_malformed_proposal_repair(self):
        fake=Fake("not JSON",candidate())
        r,rc=self.run_flow(fake,repairs=1)
        self.assertEqual(rc,0)
        self.assertEqual(r["attempts"][0]["status"],"invalid_model_proposal")

@unittest.skipUnless(os.environ.get("GLIMMER_GUIDED_REAL_QA")=="1","Explicit opt-in synthetic real QA.")
class Real(unittest.TestCase):
    def test_real_python_with_mock_model(self):
        with tempfile.TemporaryDirectory() as name:
            registry=languages.Registry(pathlib.Path(name)/"guides");registry.initialize()
            sha=registry.enable("python")["sha256"]
            fake=Fake(candidate("print(int(input())*3)"),candidate("print(int(input())*2)"))
            request={"objective":"Double the input integer.","cases":[{"stdin":"3\n","expected_stdout":"6\n"},{"stdin":"5\n","expected_stdout":"10\n"}]}
            r,rc=g.workflow(fake,registry,"python",sha,request,qa_mode="test",approve_qa=True,repairs=1)
            self.assertEqual(rc,0,r)
            self.assertEqual(r["status"],"user_cases_pass")
            self.assertEqual([x["status"] for x in r["attempts"]],["test_failure_or_infrastructure_failure","tests_pass"])

    @unittest.skipUnless(os.environ.get("GLIMMER_GUIDED_RUST_TOOLCHAIN"),"Explicit Rust toolchain required.")
    def test_real_rust_compile_with_mock_model(self):
        with tempfile.TemporaryDirectory() as name:
            registry=languages.Registry(pathlib.Path(name)/"guides");registry.initialize()
            sha=registry.enable("rust")["sha256"]
            fake=Fake(candidate('pub fn twice(x:i32)->i32 { "bad" }',"rust"),
                      candidate("pub fn twice(x:i32)->i32 { x*2 }","rust"))
            r,rc=g.workflow(fake,registry,"rust",sha,{"objective":"Double an integer."},
                            qa_mode="compile",approve_qa=True,repairs=1,
                            rust_toolchain=os.environ["GLIMMER_GUIDED_RUST_TOOLCHAIN"])
            self.assertEqual(rc,0,r)
            self.assertEqual(r["status"],"compile_only_pass")
            self.assertEqual([x["status"] for x in r["attempts"]],["compile_error_or_infrastructure_failure","compile_pass"])

if __name__=="__main__":unittest.main()
