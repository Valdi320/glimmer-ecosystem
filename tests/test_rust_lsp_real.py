"""Opt-in real Rust Analyzer test, using separately installed trusted tools."""
import os
import unittest
from glimmer_core import rust_lsp as r
from test_rust_lsp import SPEC,FILES

@unittest.skipUnless(os.environ.get("GLIMMER_RUST_LSP_REAL")=="1","Explicit Rust Analyzer opt-in.")
class RealRustLSP(unittest.TestCase):
    def options(self):
        return {"rust_analyzer":os.environ["GLIMMER_RUST_ANALYZER"],"rust_toolchain":os.environ["GLIMMER_QA_RUST_TOOLCHAIN"]}
    def test_cross_module_definition(self):
        d=r.run(SPEC,**self.options())
        self.assertEqual(d["status"],"response",d)
        self.assertEqual(d["locations"],[{"file":"src/util.rs","range":{"start":{"line":0,"character":7},"end":{"line":0,"character":12}}}])
        self.assertFalse(d["runtime_relationships_verified"]);self.assertFalse(d["cargo_dependencies_resolved"])
    def test_hover(self):
        d=r.run(SPEC|{"operation":"hover"},**self.options())
        self.assertEqual(d["status"],"response",d);self.assertIn("pub fn twice",d["hover_text"]);self.assertIn("i32",d["hover_text"])
    def test_unknown(self):
        files=FILES|{"src/lib.rs":FILES["src/lib.rs"].replace("twice","unknown_node")}
        d=r.run(SPEC|{"files":files},**self.options())
        self.assertNotEqual(d["status"],"response",d)
if __name__=="__main__":unittest.main()
