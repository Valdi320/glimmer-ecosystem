import os
import pathlib
import tempfile
import unittest
from glimmer_core import go_qa as g,code_qa as q
SOURCE='package main\nimport "fmt"\nfunc main(){var n int; fmt.Scan(&n); fmt.Println(n*2)}'
CASES=[{"stdin":"3\n","expected_stdout":"6\n"},{"stdin":"0\n","expected_stdout":"0\n"}]
def spec(src=SOURCE,mode="test",cases=CASES):return {"source":src,"mode":mode,"cases":cases}
class Validation(unittest.TestCase):
    def test_explicit(self):self.assertEqual(g.validate(spec())["cases"],CASES)
    def test_reject_config(self):
        with self.assertRaises(ValueError):g.validate(dict(spec(),go_mod="external"))
    def test_modes(self):
        for d in (spec(mode="test",cases=[]),spec(mode="compile"),spec(mode="install")):
            with self.assertRaises(ValueError):g.validate(d)
    def test_limits(self):
        for d in (spec("x"*80001),dict(spec(),timeout=True),dict(spec(),cases=CASES*5)):
            with self.assertRaises(ValueError):g.validate(d)
    def test_go_path(self):
        with self.assertRaises(ValueError):g.trusted_go("relative")
    def test_intermediate_limit_specific(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)
            generic=q.isolated_command(p,"test.scope",["/usr/bin/true"],writable=True)
            compile=q.isolated_command(p,"test.scope",["/usr/bin/true"],writable=True,go=p)
            read=q.isolated_command(p,"test.scope",["/usr/bin/true"],writable=False,go=p)
            self.assertIn(q.limit_arg("fsize",q.ARTIFACT_LIMIT),generic);self.assertIn(q.limit_arg("fsize",16*1024*1024),compile);self.assertIn(q.limit_arg("fsize",q.ARTIFACT_LIMIT),read)
@unittest.skipUnless(os.environ.get("GLIMMER_GO_REAL_QA")=="1","Explicit real Go opt-in")
class Real(unittest.TestCase):
    def do(self,data):return g.run(data,go=os.environ["GLIMMER_QA_GO"])
    def test_real_good(self):
        r=self.do(spec());self.assertEqual(r["status"],"tests_pass",r);self.assertTrue(all(x["passed"] for x in r["cases"]))
    def test_real_mutant(self):
        r=self.do(spec(SOURCE.replace("n*2","n+1")));self.assertEqual(r["status"],"test_failure_or_infrastructure_failure",r)
    def test_bad_go(self):
        r=self.do(spec("package main\nfunc main( {","compile",[]));self.assertEqual(r["status"],"compile_error_or_infrastructure_failure",r)
        self.assertIn("syntax",r["steps"][-1]["output"].lower())
    def test_external_import(self):
        r=self.do(spec('package main\nimport _ "example.com/not-installed"\nfunc main(){}',"compile",[]))
        self.assertEqual(r["status"],"compile_error_or_infrastructure_failure",r)
        self.assertIn("not-installed",r["steps"][-1]["output"])
    def test_readonly(self):
        r=self.do(spec('package main\nimport "os"\nfunc main(){if err:=os.WriteFile("/work/forbidden",[]byte("x"),0600);err!=nil{panic(err)}}',"test",[{"stdin":"","expected_stdout":""}]))
        self.assertEqual(r["status"],"test_failure_or_infrastructure_failure",r)
if __name__=="__main__":unittest.main()
