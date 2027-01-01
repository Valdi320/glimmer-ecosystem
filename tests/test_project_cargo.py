import os,pathlib,tempfile,hashlib,unittest
from unittest.mock import patch
from glimmer_core import project_cargo as pc,project_capabilities as caps
FILES={"src/lib.rs":"mod util; pub fn double(x:u32)->u32 {util::double(x)} #[cfg(test)] mod tests {use super::*; #[test] fn positive(){assert_eq!(double(3),6)} #[test] fn zero(){assert_eq!(double(0),0)}}",
       "src/util.rs":"pub fn double(x:u32)->u32{x*2}"}
REQ={"mode":"test","paths":list(FILES)}
RUNTIME={"rust_toolchain":"/tmp/fixture/rust","zig_toolchain":"/tmp/fixture/zig"}
class SelectedCargo(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        d=pathlib.Path(self.temp.name);root=d/"project";root.mkdir();self.src=root/"scope";self.src.mkdir();(self.src/"src").mkdir()
        for name,value in FILES.items():(self.src/name).write_text(value)
        (root/"outside.rs").write_text("fn outside(){}")
        (self.src/"Cargo.toml").write_text("untrusted real manifest intentionally not copied")
        self.reg=caps.Registry(d/"registry");self.reg.initialize();self.reg.grant("rust-read",str(root),"scope",["project_read"])
    def preview(self,req=REQ,**runtime):return pc.preview(self.reg,"rust-read",req,**(runtime or RUNTIME))
    def fake(self,spec,**kw):
        self.assertEqual(set(spec["files"]),set(FILES))
        return {"status":"tests_reported_pass","reported_tests_passed":2,"files_sha256":{n:hashlib.sha256(v.encode()).hexdigest() for n,v in spec["files"].items()}}
    def run_qa(self,approval,runner=None,confirm=True,**runtime):
        return pc.run(self.reg,"rust-read",REQ,approval,confirm=confirm,runner=runner or self.fake,**(runtime or RUNTIME))
    def test_preview_no_execute_and_binding(self):
        with patch.object(pc.cargo_qa,"run") as run:
            p=self.preview();run.assert_not_called();self.assertFalse(p["execution_performed"])
        self.assertEqual(len(p["sources"]),2)
        self.assertNotIn("text",p["sources"][0])
    def test_run_preserves_production(self):
        p=self.preview();r=self.run_qa(p["approval"])
        self.assertEqual(r["status"],"tests_reported_pass");self.assertFalse(r["independent_test_attestation"])
        self.assertTrue(r["source_snapshot_rechecked"]);self.assertFalse(r["production_actions_executed"])
        self.assertEqual((self.src/"Cargo.toml").read_text(),"untrusted real manifest intentionally not copied")
        self.assertFalse((self.src/"target").exists())
    def test_explicit_and_changed_runtime(self):
        p=self.preview()
        with self.assertRaises(ValueError):self.run_qa(p["approval"],confirm=False)
        with self.assertRaises(ValueError):self.run_qa(p["approval"],rust_toolchain="/tmp/fixture/changed",zig_toolchain=RUNTIME["zig_toolchain"])
    def test_changed_source_before_and_after(self):
        p=self.preview();(self.src/"src/util.rs").write_text("fn changed(){}")
        with self.assertRaises(ValueError):self.run_qa(p["approval"])
        (self.src/"src/util.rs").write_text(FILES["src/util.rs"])
        def changed(spec,**kw):
            (self.src/"src/util.rs").write_text("fn changed(){}");return self.fake(spec,**kw)
        with self.assertRaises(ValueError):self.run_qa(p["approval"],runner=changed)
    def test_revocation(self):
        p=self.preview()
        def revoked(spec,**kw):
            self.reg.revoke("rust-read");return self.fake(spec,**kw)
        with self.assertRaises(ValueError):self.run_qa(p["approval"],runner=revoked)
    def test_no_scope_escape(self):
        for req in (REQ|{"paths":["../outside.rs"]},REQ|{"paths":["Cargo.toml","src/lib.rs"]},REQ|{"paths":["src/lib.rs","src/lib.rs"]},REQ|{"paths":["src/util.rs"]}):
            with self.subTest(req=req),self.assertRaises(ValueError):self.preview(req)
    def test_bad_receipt(self):
        p=self.preview()
        def bad(spec,**kw):
            r=self.fake(spec,**kw);r["files_sha256"]["src/util.rs"]="0"*64;return r
        with self.assertRaises(ValueError):self.run_qa(p["approval"],runner=bad)
    def test_failure_not_promoted(self):
        p=self.preview()
        def failed(spec,**kw):
            r=self.fake(spec,**kw);r["status"]="test_failure_or_infrastructure_failure";r["reported_tests_passed"]=0;return r
        self.assertEqual(self.run_qa(p["approval"],runner=failed)["status"],"test_failure_or_infrastructure_failure")

@unittest.skipUnless(os.environ.get("GLIMMER_PROJECT_CARGO_REAL")=="1","Explicit real project Cargo test")
class Real(unittest.TestCase):
    def setUp(self):SelectedCargo.setUp(self)
    def exercise(self,mode):
        req=REQ|{"mode":mode}
        opts={"rust_toolchain":os.environ["GLIMMER_QA_RUST_TOOLCHAIN"],"zig_toolchain":os.environ.get("GLIMMER_QA_ZIG_TOOLCHAIN") if mode=="test" else None,"compile_seconds":20}
        plan=pc.preview(self.reg,"rust-read",req,**opts)
        before={n:(self.src/n).read_bytes() for n in FILES}
        result=pc.run(self.reg,"rust-read",req,plan["approval"],confirm=True,**opts)
        self.assertEqual(before,{n:(self.src/n).read_bytes() for n in FILES})
        self.assertEqual((self.src/"Cargo.toml").read_text(),"untrusted real manifest intentionally not copied")
        self.assertFalse((self.src/"target").exists())
        self.assertTrue(result["source_snapshot_rechecked"])
        self.assertFalse(result["independent_test_attestation"])
        return result
    def test_real_good(self):
        r=self.exercise("test");self.assertEqual(r["status"],"tests_reported_pass",r);self.assertEqual(r["qa"]["reported_tests_passed"],2)
    def test_real_mutant(self):
        (self.src/"src/util.rs").write_text("pub fn double(x:u32)->u32{x+1}")
        r=self.exercise("test");self.assertEqual(r["status"],"test_failure_or_infrastructure_failure",r)
        self.assertIn("FAILED",r["qa"]["steps"][-1]["output"])
    def test_real_compile_failure(self):
        (self.src/"src/util.rs").write_text('pub fn double(x:u32)->u32 {"wrong"}')
        r=self.exercise("check");self.assertEqual(r["status"],"check_failure_or_infrastructure_failure",r)
    def test_real_check(self):
        r=self.exercise("check");self.assertEqual(r["status"],"check_pass",r)
