"""Opt-in real Graphify sandbox exercise; no third-party install or downloads."""
import json
import os
import pathlib
import tempfile
import unittest
from glimmer_core import graphify_query as q,project_capabilities as caps

@unittest.skipUnless(os.environ.get("GLIMMER_GRAPHIFY_REAL")=="1","Explicit installed Graphify opt-in.")
class RealGraphify(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        d=pathlib.Path(self.temp.name);root=d/"project";root.mkdir();(root/"src").mkdir()
        self.graph=root/"src"/"graph.json"
        self.reg=caps.Registry(d/"registry");self.reg.initialize();self.reg.grant("graph-read",str(root),"src",["project_read"])
        self.opts=dict(python_root=os.environ["GLIMMER_GRAPHIFY_PYTHON"],packages=os.environ["GLIMMER_GRAPHIFY_PACKAGES"],confirm_trusted_runtime=True)
    def save(self,nodes,edges):
        g={"directed":True,"multigraph":False,"graph":{},"nodes":[{"id":f"node_{i:03d}","label":f"Node_{i:03d}","source_file":f"src/module_{i:03d}.py","file_type":"code"} for i in range(nodes)],
            "links":[{"source":f"node_{a:03d}","target":f"node_{b:03d}","relation":"calls","confidence":"EXTRACTED"} for a,b in edges]}
        self.original=json.dumps(g);self.graph.write_text(self.original)
    def run_query(self,op,args):
        r,rc=q.query(self.reg,"graph-read",{"graph":"graph.json","operation":op,"arguments":args},**self.opts)
        self.assertTrue(r["sandbox_preflight"]);self.assertEqual(self.graph.read_text(),self.original)
        self.assertFalse(r["runtime_relationships_verified"])
        return r["result"]["output"],rc
    def test_graph_operations(self):
        self.save(3,[(0,1),(1,2)])
        for op,args,required in (
                ("path",["Node_000","Node_002"],["2 hops","Node_000","Node_002"]),
                ("explain",["Node_001"],["Node_000","Node_002"]),
                ("affected",["Node_002"],["Node_000","Node_001"]),
                ("query",["Which function calls Node_001?"],["Traversal: BFS","Node_001"])):
            output,rc=self.run_query(op,args);self.assertEqual(rc,0,output)
            for value in required:self.assertIn(value,output)
        with self.assertRaises(ValueError):self.run_query("path",["missing-node-987654","Node_002"])
    def test_scale(self):
        self.save(300,[(i,i+1) for i in range(299)]+[(i,i+2) for i in range(0,120,2)])
        output,rc=self.run_query("path",["Node_000","Node_020"])
        self.assertEqual(rc,0,output);self.assertIn("10 hops",output)
if __name__=="__main__":unittest.main()
