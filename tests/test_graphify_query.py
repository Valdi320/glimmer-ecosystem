import copy
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import graphify_query as q,project_capabilities as caps,code_qa
GRAPH={"directed":True,"multigraph":False,"graph":{},"nodes":[{"id":"a"},{"id":"b"}],"links":[{"source":"a","target":"b"}]}
REQUEST={"graph":"graph.json","operation":"path","arguments":["a","b"]}
def receipt(output="Graphify result",**kw):
    return {"phase":"graphify-query","returncode":0,"timeout":False,"output_incomplete":False,"output":output}|kw
class Graphify(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        d=pathlib.Path(self.temp.name);root=d/"project";root.mkdir();(root/"src").mkdir()
        self.graph=root/"src"/"graph.json";self.original=json.dumps(GRAPH);self.graph.write_text(self.original)
        self.registry=caps.Registry(d/"registry");self.registry.initialize();self.registry.grant("graph-read",str(root),"src",["project_read"])
        self.runtime=("/fiction/py","/fiction/site-packages")
    def run_query(self,*,request=REQUEST,runner=None,approval=True):
        if runner is None:runner=lambda work,args,**kw:receipt("GLIMMER_SANDBOX_OK" if kw["label"]=="graphify-preflight" else "Shortest path (1 hops):\n  a --calls--> b")
        with patch.object(q,"trusted_runtime",return_value=(self.runtime,"/opt/graphify-python/bin/python3.12")),patch.object(code_qa,"check_dependencies"):
            return q.query(self.registry,"graph-read",request,python_root="dummy",packages="dummy",confirm_trusted_runtime=approval,runner=runner)
    def test_graph(self):
        self.assertEqual(q.graph_schema(json.dumps(GRAPH)),(2,1))
        for bad in ({"directed":True,"multigraph":False,"nodes":[{"id":"a"},{"id":"a"}],"links":[]},
                    {"directed":True,"multigraph":False,"nodes":[{"id":"a"}],"links":[{"source":"a","target":"missing"}]},
                    GRAPH|{"edges":[]},GRAPH|{"directed":1},GRAPH|{"nodes":[]},GRAPH|{"links":[{"source":[],"target":"b"}]},GRAPH|{"links":[{"source":"a","target":"b","_src":"missing","_tgt":"b"}]}):
            with self.assertRaises(ValueError):q.graph_schema(json.dumps(bad))
        with self.assertRaises(ValueError):q.graph_schema('{"directed":false,"directed":true}')
    def test_result(self):
        calls=[]
        def runner(work,args,**kw):
            calls.append((args,kw));return receipt("GLIMMER_SANDBOX_OK" if len(calls)==1 else "Shortest path (1 hops):\n  a --calls--> b")
        r,rc=self.run_query(runner=runner)
        self.assertEqual(rc,0);self.assertEqual(r["status"],"graphify_output");self.assertFalse(r["runtime_relationships_verified"])
        self.assertTrue(r["sandbox_preflight"]);self.assertEqual(calls[1][0][-5:],["path","a","b","--graph",q.GRAPH_PATH])
        self.assertEqual(self.graph.read_text(),self.original)
    def test_exact_node_resolution(self):
        self.assertEqual(q.resolve_exact(self.original,REQUEST),["a","b"])
        with self.assertRaises(ValueError):self.run_query(request=REQUEST|{"arguments":["missing-node-987654","b"]})
        graph=copy.deepcopy(GRAPH);graph["nodes"][0]["label"]="b"
        with self.assertRaises(ValueError):q.resolve_exact(json.dumps(graph),REQUEST)
        def run(work,args,**kw):return receipt("GLIMMER_SANDBOX_OK" if kw["label"]=="graphify-preflight" else "warning: source match was ambiguous")
        result,rc=self.run_query(runner=run);self.assertEqual(rc,3);self.assertTrue(result["upstream_ambiguity_warning"])
    def test_output_wrong_endpoint(self):
        for output in ("Shortest path (1 hops):\n  unknown --calls--> b","No path found","Shortest path (1 hops):\n  a --calls--> wrong"):
            def runner(work,args,**kw):return receipt("GLIMMER_SANDBOX_OK" if kw["label"]=="graphify-preflight" else output)
            r,rc=self.run_query(runner=runner);self.assertEqual(rc,3);self.assertFalse(r["displayed_endpoint_identity_checked"])
        self.assertTrue(q.output_identity(self.original,"explain",["b"],"Node: b\n  ID:        b"))
        self.assertFalse(q.output_identity(self.original,"explain",["b"],"Node: a\n  ID:        a"))
        self.assertTrue(q.output_identity(self.original,"affected",["b"],"Affected nodes for b\n"))
    def test_reject_approval_and_unspecified_operations(self):
        with self.assertRaises(ValueError):self.run_query(approval=False)
        for op in ("update","cluster","clone","install","save-result"):
            with self.assertRaises(ValueError):self.run_query(request=REQUEST|{"operation":op})
        for arg in ("--graph","-h","\nattack"):
            with self.assertRaises(ValueError):self.run_query(request=REQUEST|{"arguments":[arg,"b"]})
    def test_scope_and_revocation(self):
        for graph in ("../graph.json","/etc/passwd","secret.json"):
            with self.assertRaises(ValueError):self.run_query(request=REQUEST|{"graph":graph})
        self.registry.revoke("graph-read")
        with self.assertRaises(ValueError):self.run_query()
    def test_preflight_failure(self):
        calls=[]
        def runner(*a,**kw):calls.append(kw);return receipt("bad preflight")
        with self.assertRaises(ValueError):self.run_query(runner=runner)
        self.assertEqual(len(calls),1)
    def test_copy_modified(self):
        def runner(work,args,**kw):
            if kw["label"]=="graphify-preflight":return receipt("GLIMMER_SANDBOX_OK")
            (work/"graphify-out"/"graph.json").write_text("changed")
            return receipt()
        with self.assertRaises(ValueError):self.run_query(runner=runner)
        self.assertEqual(self.graph.read_text(),self.original)
    def test_changed_original(self):
        def runner(work,args,**kw):
            if kw["label"]=="graphify-preflight":return receipt("GLIMMER_SANDBOX_OK")
            self.graph.write_text(self.original+" ")
            return receipt()
        with self.assertRaises(ValueError):self.run_query(runner=runner)
    def test_incomplete(self):
        for kw in ({"timeout":True},{"returncode":1},{"output_incomplete":True}):
            def run(work,args,**k):
                return receipt("GLIMMER_SANDBOX_OK") if k["label"]=="graphify-preflight" else receipt(**kw)
            r,rc=self.run_query(runner=run);self.assertEqual(rc,3);self.assertTrue(r["untrusted_output"])
    def test_fixed_mounts(self):
        cmd=code_qa.isolated_command(pathlib.Path("/tmp/fiction"),"fixture.scope",["/usr/bin/python3"],graphify=self.runtime)
        self.assertIn("--unshare-all",cmd)
        for path,target in zip(self.runtime,("/opt/graphify-python","/opt/graphify-packages")):
            i=cmd.index(target);self.assertEqual(cmd[i-2:i+1],["--ro-bind",path,target])
        plain=code_qa.isolated_command(pathlib.Path("/tmp/fiction"),"fixture.scope",["/usr/bin/python3"])
        self.assertNotIn("/opt/graphify-python",plain)
    def test_runtime_shape(self):
        with self.assertRaises(ValueError):q.trusted_runtime("/","/")
if __name__=="__main__":unittest.main()
