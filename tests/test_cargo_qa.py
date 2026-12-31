import os
import pathlib
import tempfile
import unittest
from glimmer_core import cargo_qa as c

FILES={"src/lib.rs":"mod util; pub fn f(x:u32)->u32{util::f(x)} #[cfg(test)] mod tests{use super::*; #[test] fn positive(){assert_eq!(f(3),6)} #[test] fn zero(){assert_eq!(f(0),0)}}","src/util.rs":"pub fn f(x:u32)->u32{x*2}"}
class Validation(unittest.TestCase):
    def test_explicit(self):
        self.assertEqual(c.validate({"mode":"test","files":FILES})["files"],FILES)
    def test_no_project_files(self):
        for name in ("Cargo.toml","Cargo.lock","build.rs","src/../other.rs","/src/a.rs",".cargo/config.toml","src/.a.rs","src/a.rs/other.rs"):
            with self.subTest(name=name),self.assertRaises(ValueError):
                c.validate({"mode":"check","files":{**FILES,name:"x"}})
    def test_missing_lib(self):
        with self.assertRaises(ValueError):c.validate({"mode":"check","files":{"src/x.rs":"x"}})
    def test_extra_fields(self):
        with self.assertRaises(ValueError):c.validate({"mode":"check","files":FILES,"dependencies":{}})
    def test_limits(self):
        for files in ({**FILES,"src/x.rs":"x"*80001},{**FILES,**{f"src/x{i}.rs":"x" for i in range(12)}},{"src/lib.rs":"x"*80000,"src/a.rs":"x"*80000,"src/b.rs":"x"}):
            with self.subTest(count=len(files)),self.assertRaises(ValueError):c.validate({"mode":"check","files":files})
    def test_flags(self):
        for action in ("check","test"):
            cmd=c.cargo_args(True,action)
            for flag in ("--offline","--locked","--lib","--jobs","1"):
                self.assertIn(flag,cmd)
        self.assertIn("--no-run",c.cargo_args(True,"test"))
    def test_count(self):
        valid="test result: ok. 2 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out; finished in 0.00s"
        self.assertEqual(c.reported_count(valid),2)
        for val in (valid.replace("2 passed","0 passed"),valid.replace("0 failed","1 failed"),valid+"\n"+valid,valid.replace("0 filtered","1 filtered"),""):
            self.assertEqual(c.reported_count(val),0)
    def test_artifact(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);(root/"target").mkdir()
            exe=root/"target"/"test-abc";exe.write_bytes(b"x");exe.chmod(0o700)
            row={"reason":"compiler-artifact","executable":"/work/target/test-abc","target":{"name":"glimmer_lab"},"profile":{"test":True}}
            self.assertEqual(c.test_executable(json.dumps(row),root),"/work/target/test-abc")
            for name in ("/usr/bin/bash","target/../test-abc","target/missing"):
                with self.subTest(name=name),self.assertRaises(ValueError):c.test_executable(json.dumps(dict(row,executable=name)),root)
            (root/"target"/"alias").symlink_to(exe)
            with self.assertRaises(ValueError):c.test_executable(json.dumps(dict(row,executable="target/alias")),root)
            with self.assertRaises(ValueError):c.test_executable(json.dumps(row)+"\n"+json.dumps(row),root)

@unittest.skipUnless(os.environ.get("GLIMMER_CARGO_REAL_QA")=="1","Explicit real Cargo test opt-in")
class Real(unittest.TestCase):
    def run_project(self,files,mode):
        return c.run({"mode":mode,"files":files},rust_toolchain=os.environ["GLIMMER_QA_RUST_TOOLCHAIN"],
            zig_toolchain=os.environ.get("GLIMMER_QA_ZIG_TOOLCHAIN") if mode=="test" else None,compile_seconds=20)
    def test_real_good(self):
        result=self.run_project(FILES,"test")
        self.assertEqual(result["status"],"tests_reported_pass",result)
        self.assertEqual(result["reported_tests_passed"],2)
        self.assertEqual([x["phase"] for x in result["steps"]],["sandbox_preflight","cargo_check","cargo_test_build","cargo_test_run"])
    def test_real_mutant(self):
        result=self.run_project({**FILES,"src/util.rs":"pub fn f(x:u32)->u32{x+1}"},"test")
        self.assertEqual(result["status"],"test_failure_or_infrastructure_failure",result)
        self.assertEqual(result["steps"][-1]["phase"],"cargo_test_run",result)
        self.assertIn("FAILED",result["steps"][-1]["output"])
    def test_no_tests(self):
        result=self.run_project({"src/lib.rs":"pub fn f()->u32{3}"},"test")
        self.assertEqual(result["status"],"test_failure_or_infrastructure_failure",result)
        self.assertIn("0 passed",result["steps"][-1]["output"])
    def test_real_compile_failure(self):
        result=self.run_project({**FILES,"src/util.rs":"pub fn f(x:u32)->u32{\"x\"}"},"check")
        self.assertEqual(result["status"],"check_failure_or_infrastructure_failure",result)
        self.assertNotEqual(result["steps"][-1]["returncode"],0)
    def test_real_check(self):
        result=self.run_project(FILES,"check")
        self.assertEqual(result["status"],"check_pass",result)
        self.assertEqual(result["reported_tests_passed"],0)
if __name__=="__main__":unittest.main()
