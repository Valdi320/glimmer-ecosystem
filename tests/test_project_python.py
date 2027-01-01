import os,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import project_python as p,project_capabilities as caps
FILES={"src/main.py":"from util import twice\nprint(twice(int(input())))\n","src/util.py":"def twice(x):\n    return x*2\n"}
REQ={"paths":list(FILES),"entry":"src/main.py","mode":"test","cases":[{"stdin":"4\n","expected_stdout":"8\n"},{"stdin":"-2\n","expected_stdout":"-4\n"}],"timeout":3}
class Selected(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        d=pathlib.Path(self.temp.name);root=d/"project";root.mkdir();self.src=root/"scope";self.src.mkdir();(self.src/"src").mkdir()
        for name,value in FILES.items():(self.src/name).write_text(value)
        (root/"outside.py").write_text("print('outside')")
        self.reg=caps.Registry(d/"registry");self.reg.initialize();self.reg.grant("python-read",str(root),"scope",["project_read"])
    def preview(self,req=REQ):return p.preview(self.reg,"python-read",req)
    def fake(self,work,args,**kw):
        label=kw["label"];out="GLIMMER_SANDBOX_OK\n" if label=="sandbox_preflight" else "GLIMMER_PYTHON_SOURCES_OK\n" if label=="compile" else REQ["cases"][int(label.split("_")[1])-1]["expected_stdout"]
        return {"phase":label,"returncode":0,"timeout":False,"output_incomplete":False,"output":out}
    def run_qa(self,approval,runner=None,confirm=True,req=REQ):
        with patch.object(p.q,"check_dependencies"):
            return p.run(self.reg,"python-read",req,approval,confirm=confirm,runner=runner or self.fake)
    def test_preview_no_execution(self):
        with patch.object(p.q,"run_isolated") as run:
            r=self.preview();run.assert_not_called();self.assertFalse(r["execution_performed"])
        self.assertNotIn("text",r["sources"][0])
    def test_mock_pass(self):
        r=self.run_qa(self.preview()["approval"]);self.assertEqual(r["status"],"tests_pass");self.assertFalse(r["production_actions_executed"])
    def test_explicit_and_changed_oracle(self):
        plan=self.preview()
        with self.assertRaises(ValueError):self.run_qa(plan["approval"],confirm=False)
        with self.assertRaises(ValueError):self.run_qa(plan["approval"],req=REQ|{"cases":[{"stdin":"2","expected_stdout":"4"}]})
    def test_scope_and_invalid_mode(self):
        for req in (REQ|{"paths":["../outside.py"]},REQ|{"entry":"other.py"},REQ|{"paths":["src/main.py","src/main.py"]},REQ|{"mode":"shell"},REQ|{"timeout":True}):
            with self.subTest(req=req),self.assertRaises(ValueError):self.preview(req)
    def test_stale_source(self):
        plan=self.preview();(self.src/"src/util.py").write_text("print('changed')")
        with self.assertRaises(ValueError):self.run_qa(plan["approval"])
    def test_change_during(self):
        plan=self.preview()
        def fake(*args,**kw):
            (self.src/"src/util.py").write_text("print('changed')");return self.fake(*args,**kw)
        with self.assertRaises(ValueError):self.run_qa(plan["approval"],runner=fake)
    def test_failed_oracle(self):
        def fake(*args,**kw):
            r=self.fake(*args,**kw)
            if kw["label"]=="case_1":r["output"]="wrong"
            return r
        r=self.run_qa(self.preview()["approval"],runner=fake)
        self.assertEqual(r["status"],"tests_failed")
@unittest.skipUnless(os.environ.get("GLIMMER_PROJECT_PYTHON_REAL")=="1","Explicit real isolated Python test")
class Real(unittest.TestCase):
    def setUp(self):Selected.setUp(self)
    def exercise(self,req=REQ):
        plan=p.preview(self.reg,"python-read",req)
        return p.run(self.reg,"python-read",req,plan["approval"],confirm=True)
    def test_real_modules(self):
        r=self.exercise();self.assertEqual(r["status"],"tests_pass",r);self.assertEqual(len(r["cases"]),2)
    def test_real_mutant(self):
        (self.src/"src/util.py").write_text("def twice(x): return x+1\n")
        r=self.exercise();self.assertEqual(r["status"],"tests_failed",r)
    def test_real_observe(self):
        r=self.exercise(REQ|{"mode":"observe","cases":[{"stdin":"5\n"}]});self.assertEqual(r["status"],"observed");self.assertEqual(r["steps"][-1]["output"],"10\n")
    def test_real_compile(self):
        (self.src/"src/util.py").write_text("def broken:")
        r=self.exercise();self.assertEqual(r["status"],"compile_failed",r)
