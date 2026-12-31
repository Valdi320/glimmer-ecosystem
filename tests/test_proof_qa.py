import copy,json,unittest
from unittest.mock import patch
from glimmer_core import proof_qa as p
REQ={"source":"print(int(input())*2)","mutant":"print(int(input())*3)","contract":{"language":"python","cases":[{"stdin":"3\n","expected_stdout":"6\n"},{"stdin":"5\n","expected_stdout":"10\n"}]}}
def fake_result(spec,kind):
    def step(phase,output=""):return {"phase":phase,"returncode":0,"timeout":False,"output_incomplete":False,"output":output}
    steps=[step("sandbox_preflight","GLIMMER_SANDBOX_OK\n"),step("compile")];cases=[]
    for i,case in enumerate(spec["cases"],1):
        output=case["expected_stdout"] if kind!="mismatch" else "wrong\n"
        steps.append(step("case_"+str(i),output));cases.append({"case":i,"passed":kind!="mismatch"})
    return {"source_sha256":p.source_hash(spec["source"]),"source_unchanged":True,"steps":steps,"cases":cases,"status":"tests_pass" if kind!="mismatch" else "test_failure_or_infrastructure_failure"}
class ProofQA(unittest.TestCase):
    def setUp(self):self.mock=patch.object(p,"tool_snapshot",return_value={"solver":"a"*64});self.mock.start();self.addCleanup(self.mock.stop)
    def run_proof(self,runner,req=REQ,**kw):
        b=p.binding(req,solver="dummy")
        return p.verify(req,solver="dummy",expected_binding=b["binding_sha256"],confirm=True,runner=runner,gate=lambda s,states:all(x==1 for x in states.values()),**kw)
    def test_exact_binding(self):
        changed=copy.deepcopy(REQ);changed["contract"]["cases"][0]["expected_stdout"]="9\n"
        self.assertNotEqual(p.binding(REQ,solver="dummy")["binding_sha256"],p.binding(changed,solver="dummy")["binding_sha256"])
    def test_bad_contract(self):
        for req in (REQ|{"mutant":REQ["source"]},REQ|{"contract":{"language":"shell","cases":[]}},REQ|{"contract":{"language":"python","cases":[REQ["contract"]["cases"][0]]}},REQ|{"contract":{"language":"python","cases":[REQ["contract"]["cases"][0]]*2}}):
            with self.subTest(req=req),self.assertRaises(ValueError):p.specification(req)
    def test_gate_admits_real_shape(self):
        r,rc=self.run_proof(lambda s,**kw:fake_result(s,"mismatch" if s["source"]==REQ["mutant"] else "pass"))
        self.assertEqual(rc,0);self.assertTrue(r["admitted"]);self.assertFalse(r["full_program_correctness_certified"])
    def test_equivalent_mutant_rejected(self):
        r,rc=self.run_proof(lambda s,**kw:fake_result(s,"pass"))
        self.assertEqual(rc,3);self.assertEqual(r["states"]["negative"],2)
    def test_infrastructure_failure_not_mutant_success(self):
        def runner(s,**kw):
            r=fake_result(s,"mismatch" if s["source"]==REQ["mutant"] else "pass")
            if s["source"]==REQ["mutant"]:r["steps"][2]["timeout"]=True
            return r
        r,rc=self.run_proof(runner);self.assertEqual(rc,3);self.assertEqual(r["states"]["negative"],2)
    def test_forged_case_flag_rejected(self):
        def runner(s,**kw):
            r=fake_result(s,"mismatch" if s["source"]==REQ["mutant"] else "pass");r["cases"][0]["passed"]=not r["cases"][0]["passed"];return r
        r,rc=self.run_proof(runner);self.assertEqual(rc,3);self.assertEqual(r["states"]["tests"],2)
    def test_source_change_rejected(self):
        def runner(s,**kw):
            r=fake_result(s,"mismatch" if s["source"]==REQ["mutant"] else "pass");r["source_unchanged"]=False;return r
        r,rc=self.run_proof(runner);self.assertEqual(rc,3);self.assertEqual(r["states"]["unchanged"],2)
    def test_invalid_binding_refuses_before_execute(self):
        with self.assertRaises(ValueError):p.verify(REQ,solver="dummy",expected_binding="0"*64,confirm=True,runner=lambda *a,**k:self.fail("executed"))
    def test_gate_contradiction_refused(self):
        b=p.binding(REQ,solver="dummy")
        with self.assertRaises(ValueError):p.verify(REQ,solver="dummy",expected_binding=b["binding_sha256"],confirm=True,runner=lambda s,**kw:fake_result(s,"pass"),gate=lambda *a:True)
