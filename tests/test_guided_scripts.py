import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import guided_code as g,languages,guided_save
from test_guided_code import Fake,candidate,receipt

class GuidedScripts(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.registry=languages.Registry(pathlib.Path(self.temp.name)/"guides")
        self.registry.initialize();self.digests={x:self.registry.enable(x)["sha256"] for x in ("javascript","typescript")}
        self.request={"objective":"Print six.","cases":[{"stdin":"","expected_stdout":"6\n"}]}
        self.addCleanup(self.temp.cleanup)
    def workflow(self,lang,fake,runner=None,**kw):
        params={"qa_mode":"test","approve_qa":True,"node":"/synthetic/node","typescript":"/synthetic/typescript" if lang=="typescript" else None}
        params.update(kw)
        if runner is not None:params["script_runner"]=runner
        with patch.object(g.script_qa,"trusted_node",return_value=True),patch.object(g.script_qa,"trusted_typescript",return_value=True):
            return g.workflow(fake,self.registry,lang,self.digests[lang],self.request,**params)
    def runner(self,spec,**kw):
        r=receipt(spec);r["steps"][1]["phase"]="javascript_syntax" if spec["language"]=="javascript" else "typescript_check_emit";return r
    def test_js_and_ts_receipts(self):
        for lang in self.digests:
            src="console.log(6);" if lang=="javascript" else "const n:number=6;console.log(n);"
            result,rc=self.workflow(lang,Fake(candidate(src,lang)),self.runner)
            self.assertEqual(rc,0,result);self.assertEqual(result["status"],"user_cases_pass")
            self.assertEqual(result["attempts"][0]["phase_status"][1]["phase"],"compile")
    def test_wrong_phase(self):
        def wrong(spec,**kw):return receipt(spec)
        r,rc=self.workflow("javascript",Fake(candidate("console.log(6);","javascript")),wrong)
        self.assertEqual(rc,3,r);self.assertEqual(r["status"],"incomplete")
    def test_no_approval(self):
        for params in ({"approve_qa":False},{"node":None},{"typescript":"/synthetic/typescript"}):
            fake=Fake()
            with self.assertRaises(ValueError):self.workflow("javascript",fake,self.runner,**params)
            self.assertFalse(fake.requests)
    def test_ts_explicit_native_compiler(self):
        fake=Fake()
        with self.assertRaises(ValueError):self.workflow("typescript",fake,self.runner,typescript=None)
        self.assertFalse(fake.requests)
    def test_no_oracle_leak(self):
        fake=Fake(candidate("console.log(6);","javascript"))
        result,rc=self.workflow("javascript",fake,self.runner)
        self.assertEqual(rc,0,result);self.assertNotIn("expected_stdout",str(fake.requests));self.assertNotIn("synthetic/node",str(fake.requests))

@unittest.skipUnless(os.environ.get("GLIMMER_GUIDED_SCRIPT_REAL")=="1","Explicit real guided script QA")
class Real(unittest.TestCase):
    def test_real_js_ts(self):
        with tempfile.TemporaryDirectory() as d:
            registry=languages.Registry(pathlib.Path(d)/"guides");registry.initialize()
            for lang in ("javascript","typescript"):
                sha=registry.enable(lang)["sha256"]
                src="console.log(6);" if lang=="javascript" else "const n:number=6;console.log(n);"
                result,rc=g.workflow(Fake(candidate(src,lang)),registry,lang,sha,{"objective":"Print six.","cases":[{"stdin":"","expected_stdout":"6\n"}]},
                    qa_mode="test",approve_qa=True,node=os.environ["GLIMMER_QA_NODE"],
                    typescript=os.environ["GLIMMER_QA_TYPESCRIPT"] if lang=="typescript" else None)
                self.assertEqual(rc,0,result);self.assertEqual(result["status"],"user_cases_pass")
    def test_real_diagnostic_repair(self):
        with tempfile.TemporaryDirectory() as d:
            registry=languages.Registry(pathlib.Path(d)/"guides");registry.initialize()
            sha=registry.enable("typescript")["sha256"]
            bad="declare const console:{log:(value:string)=>void}; console.log(6);"
            good="console.log(6);"
            fake=Fake(candidate(bad,"typescript"),candidate(good,"typescript"))
            result,rc=g.workflow(fake,registry,"typescript",sha,{"objective":"Print six.","cases":[{"stdin":"","expected_stdout":"6\n"}]},
                qa_mode="test",approve_qa=True,repairs=1,node=os.environ["GLIMMER_QA_NODE"],
                typescript=os.environ["GLIMMER_QA_TYPESCRIPT"])
            self.assertEqual(rc,0,result);self.assertEqual(len(result["attempts"]),2)
            self.assertEqual(result["attempts"][0]["status"],"compile_error_or_infrastructure_failure")
            self.assertIn("TS2451",str(fake.requests[1]))
            self.assertNotIn("expected_stdout",str(fake.requests))
if __name__=="__main__":unittest.main()
