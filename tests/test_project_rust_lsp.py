import hashlib
import pathlib
import tempfile
import unittest
from glimmer_core import project_rust_lsp as r,project_capabilities as caps
from test_rust_lsp import SPEC,FILES
REQUEST={k:v for k,v in SPEC.items() if k!="files"}|{"paths":list(FILES)}
class ProjectRustLSP(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        d=pathlib.Path(self.temp.name);root=d/"project";root.mkdir();self.src=root/"scope";self.src.mkdir();(self.src/"src").mkdir()
        for name,value in FILES.items():(self.src/name).write_text(value)
        (root/"outside.rs").write_text("fn outside(){}")
        self.reg=caps.Registry(d/"registry");self.reg.initialize();self.reg.grant("rust-read",str(root),"scope",["project_read"])
    def runner(self,spec,**kw):
        return {"status":"response","locations":[{"file":"src/util.rs","range":{"start":{"line":0,"character":7},"end":{"line":0,"character":12}}}],
                "files_sha256":{n:hashlib.sha256(v.encode()).hexdigest() for n,v in spec["files"].items()}}
    def query(self,req=REQUEST,*,approval=True,runner=None):
        return r.query(self.reg,"rust-read",req,rust_analyzer="dummy",rust_toolchain="dummy",confirm_trusted_runtime=approval,runner=runner or self.runner)
    def test_scope_and_receipt(self):
        d=self.query();self.assertEqual(d["status"],"observed_lsp_response");self.assertTrue(d["source_snapshot_rechecked"]);self.assertFalse(d["production_actions_executed"])
        self.assertEqual(len(d["sources"]),2);self.assertEqual(d["lsp"]["locations"][0]["file"],"src/util.rs")
    def test_invalid_requests(self):
        for req in (REQUEST|{"paths":["../outside.rs"]},REQUEST|{"paths":["src/lib.rs","src/lib.rs"]},REQUEST|{"crate_root":"outside.rs"},REQUEST|{"operation":"rename"},REQUEST|{"character":True}):
            with self.assertRaises(ValueError):self.query(req)
        with self.assertRaises(ValueError):self.query(approval=False)
    def test_changed_source(self):
        def fake(spec,**kw):
            (self.src/"src/lib.rs").write_text("mod changed;");return self.runner(spec,**kw)
        with self.assertRaises(ValueError):self.query(runner=fake)
    def test_revocation(self):
        def fake(spec,**kw):
            self.reg.revoke("rust-read");return self.runner(spec,**kw)
        with self.assertRaises(ValueError):self.query(runner=fake)
    def test_mismatch_digest(self):
        def fake(spec,**kw):
            d=self.runner(spec,**kw);d["files_sha256"]["src/util.rs"]="0"*64;return d
        with self.assertRaises(ValueError):self.query(runner=fake)
    def test_unconfirmed(self):
        d=self.query(runner=lambda *a,**kw:{"status":"empty_response"});self.assertEqual(d["status"],"unconfirmed_lsp_response")
    def test_read_budget(self):
        (self.src/"src/lib.rs").write_text("a"*80001)
        with self.assertRaises(ValueError):self.query()
if __name__=="__main__":unittest.main()
