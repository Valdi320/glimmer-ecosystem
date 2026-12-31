import copy
import hashlib
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import graphify_build as b,graphify_query as q,project_capabilities as caps,code_qa

DATA={"paths":["a.py","b.py"]}
GRAPH={"directed":True,"multigraph":False,"graph":{},"nodes":[{"id":"a","source_file":"a.py"},{"id":"b","source_file":"b.py"}],"links":[{"source":"a","target":"b","source_file":"a.py"}]}
def phase(output,**kw):
    return {"phase":"graphify-build","returncode":0,"timeout":False,"output_incomplete":False,"output":output,"seconds":0.1}|kw
class GraphifyBuild(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        d=pathlib.Path(self.temp.name);self.root=d/"project";self.root.mkdir();self.src=self.root/"src";self.src.mkdir()
        (self.src/"a.py").write_text("import b\n")
        (self.src/"b.py").write_text("def f():pass\n")
        (self.src/"unselected.py").write_text("raise RuntimeError('not selected')\n")
        self.reg=caps.Registry(d/"registry");self.reg.initialize();self.reg.grant("graph-read",str(self.root),"src",["project_read"])
    def run_build(self,request=DATA,*,graph=GRAPH,approval=True,mutation=None):
        def runner(work,args,**kw):
            if kw["label"]=="graphify-build-preflight":return phase("GLIMMER_SANDBOX_OK")
            self.assertEqual(args[-2:],["update","/work/project"])
            self.assertFalse((work/"project"/"unselected.py").exists())
            p=work/"project"/"graphify-out";p.mkdir()
            (p/"graph.json").write_text(json.dumps(graph))
            if mutation:mutation(work)
            return phase("no LLM needed")
        with patch.object(q,"trusted_runtime",return_value=(("/fiction/py","/fiction/site-packages"),"/opt/graphify-python/bin/python3.12")),patch.object(code_qa,"check_dependencies"):
            return b.build(self.reg,"graph-read",request,python_root="dummy",packages="dummy",confirm_trusted_runtime=approval,runner=runner)
    def test_build(self):
        r=self.run_build();self.assertEqual(r["status"],"observed_graph_artifact");self.assertFalse(r["semantic_extraction_verified"])
        self.assertEqual(r["graph_nodes"],2);self.assertEqual(r["graph_edges"],1);self.assertEqual(r["graph_sha256"],hashlib.sha256(r["graph_text"].encode()).hexdigest())
        self.assertFalse((self.src/"graphify-out").exists())
    def test_reject_unselected(self):
        graph=copy.deepcopy(GRAPH);graph["nodes"][0]["source_file"]="unselected.py"
        with self.assertRaises(ValueError):self.run_build(graph=graph)
        graph=copy.deepcopy(GRAPH);graph["links"][0]["source_file"]="/etc/passwd"
        with self.assertRaises(ValueError):self.run_build(graph=graph)
    def test_incomplete(self):
        graph=copy.deepcopy(GRAPH);graph["nodes"]=graph["nodes"][:1];graph["links"]=[]
        with self.assertRaises(ValueError):self.run_build(graph=graph)
    def test_changed_original(self):
        with self.assertRaises(ValueError):self.run_build(mutation=lambda work:(self.src/"a.py").write_text("changed"))
    def test_changed_copy(self):
        with self.assertRaises(ValueError):self.run_build(mutation=lambda work:(work/"project"/"a.py").write_text("changed"))
        self.assertEqual((self.src/"a.py").read_text(),"import b\n")
    def test_invalid_requests(self):
        for req in ({"paths":["../out.py"]},{"paths":["a.py","a.py"]},{"paths":["file.md"]},{"paths":["graphify-out/a.py"]}):
            with self.assertRaises(ValueError):self.run_build(request=req)
        with self.assertRaises(ValueError):self.run_build(approval=False)
    def test_revocation(self):
        self.reg.revoke("graph-read")
        with self.assertRaises(ValueError):self.run_build()
    def test_revoke_after_runtime(self):
        with self.assertRaises(ValueError):self.run_build(mutation=lambda work:self.reg.revoke("graph-read"))
if __name__=="__main__":unittest.main()
