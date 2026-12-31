"""Opt-in real project-scope Rust definition with source recheck."""
import os
import pathlib
import tempfile
import unittest
from glimmer_core import project_rust_lsp as r,project_capabilities as caps
from test_rust_lsp import FILES
from test_project_rust_lsp import REQUEST

@unittest.skipUnless(os.environ.get("GLIMMER_RUST_LSP_REAL")=="1","Explicit Rust Analyzer opt-in.")
class RealProjectRustLSP(unittest.TestCase):
    def test_scoped_definition(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)/"project";root.mkdir();scope=root/"scope";scope.mkdir();(scope/"src").mkdir()
            for name,text in FILES.items():(scope/name).write_text(text)
            (root/"outside.rs").write_text("fn outside(){}")
            reg=caps.Registry(pathlib.Path(d)/"registry");reg.initialize();reg.grant("rust-read",str(root),"scope",["project_read"])
            opts={"rust_analyzer":os.environ["GLIMMER_RUST_ANALYZER"],"rust_toolchain":os.environ["GLIMMER_QA_RUST_TOOLCHAIN"],"confirm_trusted_runtime":True}
            result=r.query(reg,"rust-read",REQUEST,**opts)
            self.assertEqual(result["status"],"observed_lsp_response",result)
            self.assertEqual(result["lsp"]["locations"],[{"file":"src/util.rs","range":{"start":{"line":0,"character":7},"end":{"line":0,"character":12}}}])
            self.assertTrue(result["source_snapshot_rechecked"]);self.assertEqual({s["path"] for s in result["sources"]},set(FILES))
            self.assertFalse(result["production_actions_executed"])
            for p,t in FILES.items():self.assertEqual((scope/p).read_text(),t)
            reg.revoke("rust-read")
            with self.assertRaises(ValueError):r.query(reg,"rust-read",REQUEST,**opts)
if __name__=="__main__":unittest.main()
