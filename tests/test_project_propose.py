import os
import pathlib
import tempfile
import unittest
import json
from glimmer_core import project_propose as p,project_capabilities as caps,project_bundle
class Fake:
    def __init__(self,result,hook=None):self.result=result;self.hook=hook;self.calls=0;self.messages=None
    def ask(self,messages,effort):
        self.calls+=1;self.messages=messages
        if self.hook:self.hook()
        return json.dumps(self.result)
class Proposal(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();d=pathlib.Path(self.temp.name)
        self.root=d/"project";self.root.mkdir(mode=0o700);self.scope=self.root/"src";self.scope.mkdir(mode=0o700)
        self.a=self.scope/"a.py";self.a.write_text("def f():return 2\n");self.a.chmod(0o600)
        self.b=self.scope/"b.py";self.b.write_text("def test():return 3\n");self.b.chmod(0o600)
        (self.root/"outside.py").write_text("outside=1\n")
        self.registry=caps.Registry(d/"grants");self.registry.initialize();self.registry.grant("read-scope",str(self.root),"src",["project_read"])
        self.req={"objective":"Make f return four.","paths":["a.py","b.py"]}
        self.valid={"changes":[{"path":"a.py","text":"def f():return 4\n"}],"explanation":"Change f only."}
        self.addCleanup(self.temp.cleanup)
    def run_model(self,m,**kw):
        params={"confirm_local_disclosure":True};params.update(kw)
        return p.propose(m,self.registry,"read-scope",self.req,**params)
    def unchanged(self):
        self.assertEqual(self.a.read_text(),"def f():return 2\n");self.assertEqual(self.b.read_text(),"def test():return 3\n")
    def test_preview_not_write_and_independent_apply(self):
        m=Fake(self.valid);r,rc=self.run_model(m);self.assertEqual(rc,0,r);self.assertEqual(r["status"],"preview_only");self.assertFalse(r["writes_performed"])
        self.unchanged();self.assertNotIn(str(self.root),str(m.messages))
        got=project_bundle.apply(r["root"],r["bundle"],r["review"]["approve_sha"])
        self.assertEqual(got["status"],"all_verified");self.assertEqual(self.a.read_text(),"def f():return 4\n");self.assertEqual(self.b.read_text(),"def test():return 3\n")
    def test_outside_or_unread(self):
        for path in ("../outside.py","new.py"):
            bad=dict(self.valid,changes=[{"path":path,"text":"x=2\n"}])
            r,rc=self.run_model(Fake(bad));self.assertEqual(rc,3,r);self.unchanged()
    def test_unknown_fields_duplicate(self):
        for bad in [dict(self.valid,allow_write=True),dict(self.valid,changes=self.valid["changes"]*2)]:
            r,rc=self.run_model(Fake(bad));self.assertEqual(rc,3,r);self.unchanged()
    def test_no_consent(self):
        m=Fake(self.valid)
        with self.assertRaises(ValueError):self.run_model(m,confirm_local_disclosure=False)
        self.assertEqual(m.calls,0);self.unchanged()
    def test_stale_context(self):
        m=Fake(self.valid,hook=lambda:self.b.write_text("external\n"))
        r,rc=self.run_model(m);self.assertEqual(rc,3,r);self.assertEqual(self.a.read_text(),"def f():return 2\n")
    def test_revoked_after_read(self):
        m=Fake(self.valid,hook=lambda:self.registry.revoke("read-scope"))
        r,rc=self.run_model(m);self.assertEqual(rc,3,r);self.unchanged()
    def test_changed_after_preview(self):
        r,rc=self.run_model(Fake(self.valid));self.assertEqual(rc,0,r)
        self.a.write_text("external\n")
        with self.assertRaises(ValueError):project_bundle.apply(r["root"],r["bundle"],r["review"]["approve_sha"])
        self.assertEqual(self.a.read_text(),"external\n")
    def test_empty_proposal(self):
        r,rc=self.run_model(Fake({"changes":[],"explanation":"No edit needed."}));self.assertEqual(rc,0,r);self.assertEqual(r["status"],"no_changes_proposed");self.unchanged()
if __name__=="__main__":unittest.main()
