"""Opt-in real Graphify build and guarded artifact save from synthetic sources."""
import hashlib
import json
import os
import pathlib
import tempfile
import unittest
from glimmer_core import graphify_build as b,graphify_query as q,project_capabilities as caps,project_patch

@unittest.skipUnless(os.environ.get("GLIMMER_GRAPHIFY_REAL")=="1","Explicit installed Graphify opt-in.")
class RealBuild(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        d=pathlib.Path(self.temp.name);self.root=d/"project";self.root.mkdir();self.src=self.root/"src";self.src.mkdir();(self.src/"out").mkdir()
        self.reg=caps.Registry(d/"registry");self.reg.initialize();self.reg.grant("graph-read",str(self.root),"src",["project_read"])
        self.opts=dict(python_root=os.environ["GLIMMER_GRAPHIFY_PYTHON"],packages=os.environ["GLIMMER_GRAPHIFY_PACKAGES"],confirm_trusted_runtime=True)
    def test_python_build_save_query(self):
        source={"alpha.py":"from beta import twice\ndef calculate(x):\n    return twice(x)\n","beta.py":"def twice(x):\n    return x * 2\n"}
        for path,text in source.items():(self.src/path).write_text(text)
        (self.src/"unselected.py").write_text("raise RuntimeError('not selected')\n")
        r=b.build(self.reg,"graph-read",{"paths":["beta.py","alpha.py"]},**self.opts)
        self.assertEqual((r["graph_nodes"],r["graph_edges"]),(4,5))
        self.assertNotIn("unselected",r["graph_text"])
        graph=json.loads(r["graph_text"]);self.assertTrue(any(e["source"]=="alpha_calculate" and e["target"]=="beta_twice" and e["relation"]=="calls" for e in graph["links"]))
        relative="src/out/graph.json";raw=r["graph_text"].encode()
        preview=project_patch.preview(str(self.root),relative,raw,create=True);self.assertFalse((self.root/relative).exists())
        result=project_patch.apply(str(self.root),relative,raw,preview["approve_sha"],create=True)
        self.assertEqual(result["after_sha256"],r["graph_sha256"])
        qresult,rc=q.query(self.reg,"graph-read",{"graph":"out/graph.json","operation":"path","arguments":["alpha_calculate","beta_twice"]},**self.opts)
        self.assertEqual(rc,0,qresult);self.assertIn("1 hops",qresult["result"]["output"])
        for path,text in source.items():self.assertEqual((self.src/path).read_text(),text)
    def test_rust_deterministic_but_incomplete_relationships(self):
        source={"main.rs":"mod util;\nfn main() { let _result = util::twice(2); }\n","util.rs":"pub fn twice(x: i32) -> i32 { x * 2 }\n"}
        for p,t in source.items():(self.src/p).write_text(t)
        r=b.build(self.reg,"graph-read",{"paths":["main.rs","util.rs"]},**self.opts)
        r2=b.build(self.reg,"graph-read",{"paths":["util.rs","main.rs"]},**self.opts)
        self.assertEqual(r["graph_sha256"],r2["graph_sha256"]);self.assertEqual(r["graph_nodes"],4)
        self.assertFalse(r["runtime_relationships_verified"]);self.assertFalse(r["semantic_extraction_verified"])
        # Upstream 0.9.58 omitted the cross-module Rust call; do not certify its absence.
        self.assertEqual(r["graph_edges"],2)
if __name__=="__main__":unittest.main()
