import hashlib
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import tool_chat as t,project_capabilities as caps,project_rust_lsp as pr
from test_tool_chat import Fake,packet,call
from test_project_rust_lsp import REQUEST
from test_rust_lsp import FILES

RUNTIME={"rust_analyzer":"/fiction/rust-analyzer","rust_toolchain":"/fiction/rust","confirm_trusted_runtime":True}
class ToolRust(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        d=pathlib.Path(self.temp.name);root=d/"project";root.mkdir();(root/"src").mkdir()
        for p,v in FILES.items():(root/p).write_text(v)
        self.reg=caps.Registry(d/"registry");self.reg.initialize();self.reg.grant("rust-read",str(root),".",["project_read"])
    def chat(self,m,**kw):
        opts={"confirm_local_disclosure":True,"rust_runtime":RUNTIME,"seconds":90}
        opts.update(kw)
        return t.conversation(m,"Find the definition.",self.reg,"rust-read",[t.RUST_OP],**opts)
    def test_explicit_and_receipt(self):
        fake=Fake(packet(call(t.RUST_OP,REQUEST)),packet(text="src/util.rs line 1"))
        calls=[]
        def fake_query(*a,**kw):
            calls.append(kw);return {"status":"observed_lsp_response","lsp":{"status":"response","locations":[{"file":"src/util.rs"}]}}
        with patch.object(pr,"query",side_effect=fake_query):
            result,rc=self.chat(fake)
        self.assertEqual(rc,0,result);self.assertEqual(result["reads"],1)
        self.assertEqual(result["receipts"][0]["operation"],t.RUST_OP)
        self.assertEqual(calls[0]["expected_grant_sha"],hashlib.sha256(caps.canonical(self.reg.status()["grants"][0])).hexdigest())
        self.assertIn("src/util.rs",fake.requests[-1][0][-1]["content"])
    def test_no_runtime_or_consent(self):
        for opts in ({"rust_runtime":None},{"rust_runtime":RUNTIME|{"confirm_trusted_runtime":False}},{"confirm_local_disclosure":False}):
            f=Fake()
            with self.assertRaises(ValueError):self.chat(f,**opts)
            self.assertFalse(f.requests)
    def test_not_granted(self):
        self.reg.revoke("rust-read")
        self.reg.grant("rust-read",str(pathlib.Path(self.temp.name)/"project"),".",["project_list"])
        with self.assertRaises(ValueError):self.chat(Fake())
    def test_not_advertised_by_default(self):
        f=Fake(packet(call(t.RUST_OP,REQUEST)))
        r,rc=t.conversation(f,"Find definition",self.reg,"rust-read",["project_read"],confirm_local_disclosure=True)
        self.assertEqual(rc,3);self.assertEqual(r["reads"],0)
    def test_short_budget(self):
        f=Fake(packet(call(t.RUST_OP,REQUEST)))
        with patch.object(pr,"query") as mocked:
            r,rc=self.chat(f,seconds=10)
        self.assertEqual(rc,3);self.assertEqual(r["reads"],0);mocked.assert_not_called()
    def test_malformed_operation(self):
        f=Fake(packet(call(t.RUST_OP,REQUEST|{"operation":"rename"})))
        with patch.object(pr,"query") as mocked:
            r,rc=self.chat(f)
        self.assertEqual(rc,3);mocked.assert_not_called()
    def test_changed_grant_before_read(self):
        gsha="0"*64
        with self.assertRaises(ValueError):pr.query(self.reg,"rust-read",REQUEST,expected_grant_sha=gsha,**RUNTIME)
    def test_revoke_after_dispatch(self):
        def fake_query(*a,**kw):
            self.reg.revoke("rust-read");return {"status":"observed_lsp_response"}
        f=Fake(packet(call(t.RUST_OP,REQUEST)))
        with patch.object(pr,"query",side_effect=fake_query):
            r,rc=self.chat(f)
        self.assertEqual(rc,3);self.assertEqual(r["reads"],0)
if __name__=="__main__":unittest.main()
