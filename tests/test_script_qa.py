import os
import unittest
from glimmer_core import script_qa as s
CASES=[{"stdin":"3\n","expected_stdout":"6\n"},{"stdin":"0\n","expected_stdout":"0\n"}]
JS='const fs=require("node:fs"); const n=Number(fs.readFileSync(0,"utf8")); console.log(n*2);'
TS='declare function require(x:string): {readFileSync(fd:number,enc:string):string}; const fs=require("node:fs"); const n:number=Number(fs.readFileSync(0,"utf8")); console.log(n*2);'
def spec(lang,source,mode="test",cases=CASES):return {"language":lang,"source":source,"mode":mode,"cases":cases}
class Validation(unittest.TestCase):
    def test_explicit(self):self.assertEqual(s.validate(spec("javascript",JS))["cases"],CASES)
    def test_extra_configuration(self):
        with self.assertRaises(ValueError):s.validate(dict(spec("typescript",TS),config="tsconfig.json"))
    def test_modes(self):
        for d in (spec("typescript",TS,"test",[]),spec("javascript",JS,"compile",CASES),spec("javascript",JS,"install")):
            with self.assertRaises(ValueError):s.validate(d)
    def test_limits(self):
        for d in (spec("javascript","x"*80001),dict(spec("javascript",JS),timeout=True),dict(spec("javascript",JS),cases=CASES*5)):
            with self.assertRaises(ValueError):s.validate(d)
    def test_paths(self):
        for f,path in ((s.trusted_node,"/usr/bin/bash"),(s.trusted_typescript,"relative")):
            with self.assertRaises((ValueError,OSError)):f(path)
@unittest.skipUnless(os.environ.get("GLIMMER_SCRIPT_REAL_QA")=="1","Explicit real script QA opt-in")
class Real(unittest.TestCase):
    def execute(self,lang,source,mode="test",cases=CASES,**kw):
        return s.run(dict(spec(lang,source,mode,cases),**kw),node=os.environ["GLIMMER_QA_NODE"],
                    typescript=os.environ["GLIMMER_QA_TYPESCRIPT"] if lang=="typescript" else None,compile_seconds=20)
    def test_real_js(self):
        r=self.execute("javascript",JS);self.assertEqual(r["status"],"tests_pass",r)
    def test_real_ts(self):
        r=self.execute("typescript",TS);self.assertEqual(r["status"],"tests_pass",r)
    def test_js_syntax(self):
        r=self.execute("javascript","const broken =", "compile",[])
        self.assertEqual(r["status"],"compile_error_or_infrastructure_failure",r)
    def test_ts_strict_null(self):
        r=self.execute("typescript","const n:number=null; console.log(n);")
        self.assertEqual(r["status"],"compile_error_or_infrastructure_failure",r)
        self.assertIn("null",r["steps"][-1]["output"]);self.assertEqual(r["cases"],[])
    def test_ts_external_dependency(self):
        r=self.execute("typescript","import item from 'uninstalled-package'; console.log(item);")
        self.assertEqual(r["status"],"compile_error_or_infrastructure_failure",r)
        self.assertEqual(r["cases"],[])
    def test_mutant(self):
        for lang,src in (("javascript",JS),("typescript",TS)):
            r=self.execute(lang,src.replace("n*2","n+1"));self.assertEqual(r["status"],"test_failure_or_infrastructure_failure",r)
    def test_readonly(self):
        r=self.execute("javascript",'require("node:fs").writeFileSync("/work/forbidden","x");',"test",[{"stdin":"","expected_stdout":""}])
        self.assertEqual(r["status"],"test_failure_or_infrastructure_failure",r)
    def test_timeout(self):
        r=self.execute("javascript","while(true){}","test",[{"stdin":"","expected_stdout":""}],timeout=1)
        self.assertEqual(r["status"],"test_failure_or_infrastructure_failure",r);self.assertTrue(r["steps"][-1]["timeout"])
if __name__=="__main__":unittest.main()
