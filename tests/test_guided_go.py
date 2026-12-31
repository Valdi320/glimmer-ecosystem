import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import guided_code as g,languages
from test_guided_code import Fake,candidate,receipt
SOURCE='package main\nimport "fmt"\nfunc main(){fmt.Println(6)}'
class GuidedGo(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.registry=languages.Registry(pathlib.Path(self.temp.name)/"guides")
        self.registry.initialize();self.sha=self.registry.enable("go")["sha256"]
        self.request={"objective":"Print six.","cases":[{"stdin":"","expected_stdout":"6\n"}]}
        self.addCleanup(self.temp.cleanup)
    def workflow(self,model,**kw):
        params={"qa_mode":"test","approve_qa":True,"go_toolchain":"/synthetic/go"}
        params.update(kw)
        with patch.object(g.go_qa,"trusted_go",return_value=True):
            return g.workflow(model,self.registry,"go",self.sha,self.request,**params)
    def test_explicit_and_receipt(self):
        model=Fake(candidate(SOURCE,"go"));calls=[]
        def runner(spec,**kw):calls.append((spec,kw));return receipt(spec)
        r,rc=self.workflow(model,go_runner=runner)
        self.assertEqual(rc,0,r);self.assertEqual(r["status"],"user_cases_pass");self.assertEqual(len(calls),1)
        self.assertNotIn("language",calls[0][0]);self.assertEqual(calls[0][1]["go"],"/synthetic/go");self.assertNotIn("expected_stdout",str(model.requests))
    def test_reject_before_model(self):
        for extra in ({"approve_qa":False},{"go_toolchain":None}):
            f=Fake()
            with self.assertRaises(ValueError):self.workflow(f,**extra)
            self.assertFalse(f.requests)
    def test_compiler_diagnostic_repair(self):
        fake=Fake(candidate("package main\nfunc main( {","go"),candidate(SOURCE,"go"))
        calls=[]
        def runner(spec,**kw):
            calls.append(1)
            if len(calls)==1:
                result=receipt(spec,status="compile_error_or_infrastructure_failure")
                result["steps"][-1]["output"]="main.go:2:12: syntax error"
                return result
            return receipt(spec)
        r,rc=self.workflow(fake,go_runner=runner,repairs=1)
        self.assertEqual(rc,0,r);self.assertEqual(len(r["attempts"]),2);self.assertIn("syntax error",str(fake.requests[1]))
@unittest.skipUnless(os.environ.get("GLIMMER_GUIDED_GO_REAL")=="1","Explicit real guided Go QA")
class Real(unittest.TestCase):
    def test_real(self):
        with tempfile.TemporaryDirectory() as d:
            registry=languages.Registry(pathlib.Path(d)/"guides");registry.initialize();sha=registry.enable("go")["sha256"]
            r,rc=g.workflow(Fake(candidate(SOURCE,"go")),registry,"go",sha,{"objective":"Print six.","cases":[{"stdin":"","expected_stdout":"6\n"}]},qa_mode="test",approve_qa=True,go_toolchain=os.environ["GLIMMER_QA_GO"],compile_seconds=20)
            self.assertEqual(rc,0,r);self.assertEqual(r["status"],"user_cases_pass")
if __name__=="__main__":unittest.main()
