import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import code_qa as qa

def spec(source="print(6)",mode="test",**kw):
    d={"language":"python","source":source,"mode":mode}
    if mode=="test":d["cases"]=[{"stdin":"","expected_stdout":"6\n"}]
    return dict(d,**kw)

class Validation(unittest.TestCase):
    def test_strict_valid(self):
        self.assertEqual(qa.validate(spec())["timeout"],5)
        self.assertEqual(qa.validate(spec(mode="compile"))["cases"],[])
    def test_invalid_and_limits(self):
        for d in (spec(source="x"*80001),spec(source=""),spec(source="\0"),spec(timeout=True),spec(timeout=11),
                  spec(language="shell"),spec(mode="run"),spec(standard="arbitrary"),
                  dict(spec(),command="bash"),spec(cases=[]),spec(cases=[{"stdin":"","expected_stdout":"x"}]*9),
                  spec(cases=[{"stdin":"x"*32001,"expected_stdout":""}]),spec(cases=[{"stdin":"","expected_stdout":"x"*32001}])):
            with self.assertRaises((ValueError,TypeError)):qa.validate(d)
    def test_no_host_fallback(self):
        with patch.object(qa,"check_dependencies"),patch.object(qa,"run_isolated",return_value={
                "returncode":1,"timeout":False,"output_incomplete":False,"output":"denied"}) as run:
            self.assertEqual(qa.run(spec())["status"],"sandbox_unavailable")
            self.assertEqual(run.call_count,1)
    def test_fixed_command_boundary(self):
        cmd=qa.isolated_command(pathlib.Path("/tmp/fiction"),"fixture.scope",["/usr/bin/python3","-I","/work/main.py"])
        self.assertIn("--unshare-all",cmd);self.assertIn("--clearenv",cmd)
        self.assertIn("MemoryMax=768M",cmd);self.assertIn("TasksMax=32",cmd)
        self.assertIn("--ro-bind",cmd);self.assertNotIn("--bind",cmd)
        self.assertNotIn("/dev/dri",cmd);self.assertNotIn(str(pathlib.Path.home()),cmd)
    def test_bad_toolchain_path(self):
        for path in (".","/tmp","/","/tmp/not-a-toolchain"):
            with self.assertRaises(ValueError):qa.trusted_rust_toolchain(path)

@unittest.skipUnless(os.environ.get("GLIMMER_QA_REAL_TESTS")=="1","Explicitly enable real namespace/cgroup tests.")
class RealSandbox(unittest.TestCase):
    def run_qa(self,data):
        r=qa.run(data)
        self.assertNotEqual(r["status"],"sandbox_unavailable",r)
        return r
    def test_exact_cases(self):
        result=self.run_qa(spec(source="print(int(input())*2)",cases=[
            {"stdin":"3\n","expected_stdout":"6\n"},{"stdin":"5\n","expected_stdout":"10\n"}]))
        self.assertEqual(result["status"],"tests_pass")
        self.assertEqual(len(result["cases"]),2)
    def test_compile_error(self):
        result=self.run_qa(spec(source="def bad(",mode="compile"))
        self.assertEqual(result["status"],"compile_error_or_infrastructure_failure")
        self.assertIn("SyntaxError",result["steps"][-1]["output"])
    def test_wrong_output_and_exception(self):
        self.assertEqual(self.run_qa(spec(source="print(5)"))["status"],"test_failure_or_infrastructure_failure")
        r=self.run_qa(spec(source="raise RuntimeError('fiction')"))
        self.assertNotEqual(r["steps"][-1]["returncode"],0)
    def test_timeout(self):
        r=self.run_qa(spec(source="while True: pass",timeout=1))
        self.assertTrue(r["steps"][-1]["timeout"])
        self.assertEqual(r["steps"][-1]["returncode"],124)
    def test_output_bound(self):
        r=self.run_qa(spec(source="print('x'*40000)"))
        self.assertTrue(r["steps"][-1]["output_incomplete"])
        self.assertLessEqual(len(r["steps"][-1]["output"].encode()),qa.MAX_OUTPUT)
    def test_isolation_and_no_external_modification(self):
        with tempfile.TemporaryDirectory() as name:
            marker=pathlib.Path(name)/"host-fixture.txt";marker.write_text("unchanged")
            code=("import os,pathlib\n"
                  f"p=pathlib.Path({str(marker)!r})\n"
                  "assert not p.exists()\n"
                  "assert not os.listdir('/home')\n"
                  "assert not os.path.exists('/dev/dri')\n"
                  "assert not os.path.exists('/run/user')\n"
                  "try:\n pathlib.Path('/work/main.py').write_text('overwrite')\nexcept OSError: pass\nelse: raise RuntimeError('work not read-only')\n"
                  "try:\n pathlib.Path('/usr/fictional-glimmer-test-forbidden').write_text('x')\nexcept OSError: pass\nelse: raise RuntimeError('usr not read-only')\n"
                  "print(6)")
            self.assertEqual(self.run_qa(spec(source=code))["status"],"tests_pass")
            self.assertEqual(marker.read_text(),"unchanged")
    @unittest.skipUnless(os.environ.get("GLIMMER_QA_RUST_TOOLCHAIN"),"Explicit Rust toolchain required.")
    def test_rust_compile_and_error(self):
        path=os.environ["GLIMMER_QA_RUST_TOOLCHAIN"]
        base={"language":"rust","mode":"compile","source":"pub fn twice(x:i32)->i32{x*2}"}
        self.assertEqual(qa.run(base,rust_toolchain=path)["status"],"compile_pass")
        invalid=dict(base,source='pub fn bad()->i32 { "wrong" }')
        result=qa.run(invalid,rust_toolchain=path)
        self.assertEqual(result["status"],"compile_error_or_infrastructure_failure")
        self.assertIn("mismatched types",result["steps"][-1]["output"])

if __name__=="__main__":unittest.main()
