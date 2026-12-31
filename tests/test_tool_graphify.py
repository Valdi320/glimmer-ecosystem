import hashlib
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import tool_chat as t,project_capabilities as caps,graphify_query as q
from test_tool_chat import Fake,packet,call
from test_tool_rust_lsp import RUNTIME
GRT={"python_root":"/fiction/py","packages":"/fiction/packages","confirm_trusted_runtime":True}
REQ={"graph":"graph.json","operation":"path","arguments":["Alpha","Gamma"]}
class ToolGraphify(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        d=pathlib.Path(self.temp.name);root=d/"project";root.mkdir();(root/"graph.json").write_text("{}")
        self.reg=caps.Registry(d/"registry");self.reg.initialize();self.reg.grant("graph-read",str(root),".",["project_read"])
    def chat(self,m,**kw):
        opts={"confirm_local_disclosure":True,"graphify_runtime":GRT,"seconds":90};opts.update(kw)
        return t.conversation(m,"Find the path.",self.reg,"graph-read",[t.GRAPH_OP],**opts)
    def test_receipt(self):
        f=Fake(packet(call(t.GRAPH_OP,REQ)),packet(text="Alpha to Gamma"))
        calls=[]
        def fake_query(*a,**kw):
            calls.append(kw);return {"status":"graphify_output","result":{"output":"Alpha to Gamma"}},0
        with patch.object(q,"query",side_effect=fake_query):
            result,rc=self.chat(f)
        self.assertEqual(rc,0,result);self.assertEqual(result["receipts"][0]["operation"],t.GRAPH_OP)
        self.assertEqual(calls[0]["expected_grant_sha"],hashlib.sha256(caps.canonical(self.reg.status()["grants"][0])).hexdigest())
        self.assertIn("Alpha to Gamma",f.requests[-1][0][-1]["content"])
    def test_no_runtime_or_disclosure(self):
        for opts in ({"graphify_runtime":None},{"graphify_runtime":GRT|{"confirm_trusted_runtime":False}},{"confirm_local_disclosure":False}):
            f=Fake()
            with self.assertRaises(ValueError):self.chat(f,**opts)
            self.assertFalse(f.requests)
    def test_no_read_grant(self):
        self.reg.revoke("graph-read");self.reg.grant("graph-read",str(pathlib.Path(self.temp.name)/"project"),".",["project_list"])
        with self.assertRaises(ValueError):self.chat(Fake())
    def test_not_advertised_by_default(self):
        f=Fake(packet(call(t.GRAPH_OP,REQ)))
        d,rc=t.conversation(f,"Find path",self.reg,"graph-read",["project_read"],confirm_local_disclosure=True)
        self.assertEqual(rc,3);self.assertEqual(d["reads"],0)
    def test_no_build_or_time(self):
        for model,opts in ((Fake(packet(call(t.GRAPH_OP,REQ|{"operation":"update"}))),{}),(Fake(packet(call(t.GRAPH_OP,REQ))),{"seconds":10})):
            with patch.object(q,"query") as mocked:
                r,rc=self.chat(model,**opts)
            self.assertEqual(rc,3);mocked.assert_not_called()
    def test_changed_scope_pre_read(self):
        with self.assertRaises(ValueError):q.query(self.reg,"graph-read",REQ,expected_grant_sha="0"*64,**GRT)
    def test_both_tools_explicit(self):
        f=Fake(packet(text="No observation"))
        r,rc=t.conversation(f,"Answer",self.reg,"graph-read",[t.GRAPH_OP,t.RUST_OP],confirm_local_disclosure=True,graphify_runtime=GRT,rust_runtime=RUNTIME)
        self.assertEqual(rc,3)
        self.assertEqual({s["function"]["name"] for s in f.requests[0][1]},{t.GRAPH_OP,t.RUST_OP})
    def test_revoke_after_dispatch(self):
        def fake_query(*a,**kw):
            self.reg.revoke("graph-read");return {"status":"graphify_output"},0
        with patch.object(q,"query",side_effect=fake_query):
            r,rc=self.chat(Fake(packet(call(t.GRAPH_OP,REQ))))
        self.assertEqual(rc,3);self.assertEqual(r["reads"],0)
if __name__=="__main__":unittest.main()
