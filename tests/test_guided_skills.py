import copy, json, pathlib, tempfile, unittest
from unittest.mock import patch
from glimmer_core import adopted_skills as a, guided_skills as g

def m(sid="numeric-sort", operation="sort-numeric"):
    return {"id":sid,"name":sid,"version":"1","aliases":["sort"],"purpose":"Sort or count",
            "guide":"Private reference guide", "sources":["https://example.com/"],
            "runtime":{"executable":"/usr/bin/sort","sha256":"a"*64,"operations":{
                operation:{"argv":["-n","{input}"],"extension":".txt","description":operation,
                           "smoke_input":"2\n1\n","smoke_output":"1\n2\n"}}}}

class Model:
    def __init__(self, value):
        self.value=value
        self.calls=[]
    def ask(self,messages,effort="high"):
        self.calls.append(messages)
        return self.value

class GuidedSkills(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.r=a.Registry(pathlib.Path(self.temp.name)/"registry")
        self.r.initialize()
        p=patch.object(a,"observed_binary",return_value=pathlib.Path("/usr/bin/sort"))
        p.start(); self.addCleanup(p.stop)
        self.allowed=[]
        for sid,op in (("numeric-sort","sort-numeric"),("line-count","count-lines")):
            manifest=m(sid,op)
            receipt=self.r.adopt(manifest,self.r.preview(manifest)["approval"],confirm=True,
                                   executor=lambda *args:{"ok":True,"untrusted_output":"1\n2\n"})
            self.allowed.append({"id":sid,"operation":op,"manifest_sha256":receipt["manifest_sha256"]})
        self.request={"objective":"Sort numbers","source":"19\n-2\n3\n","allowed":self.allowed}
        self.p=g.snapshot(self.r,self.request)
    def select(self,value='{"choice":0}'):
        model=Model(value)
        result=g.select(model,self.r,self.request,self.p["approval"],confirm_local_disclosure=True)
        return model,result
    def test_preview_select_private(self):
        model,result=self.select()
        self.assertEqual(result["choice"],0)
        self.assertFalse(result["execution_performed"])
        body=model.calls[0][1]["content"]
        for secret in ("19","Private reference guide","/usr/bin/sort","manifest_sha256","smoke_input","{input}"):
            self.assertNotIn(secret,body)
    def test_no_fit(self):
        _,result=self.select('{"choice":null}')
        self.assertEqual(result["status"],"no_fit")
    def test_invalid_selection(self):
        for value in ('{"choice":true}','{"choice":-1}','{"choice":2}','{"choice":0,"argv":["-r"]}','{"choice":"0"}','{"choice":0,"choice":1}','[]'):
            with self.subTest(value=value),self.assertRaises((ValueError,TypeError)):
                self.select(value)
    def test_no_disclosure_without_approval(self):
        model=Model('{"choice":0}')
        for approval,confirm in ((self.p["approval"],False),("x",True)):
            with self.assertRaises(ValueError):
                g.select(model,self.r,self.request,approval,confirm_local_disclosure=confirm)
        self.assertEqual(model.calls,[])
    def test_exact_execution(self):
        _,result=self.select()
        with patch.object(self.r,"run",return_value={"result":{"ok":True,"untrusted_output":"-2\n3\n19\n"}}) as run:
            out=g.execute(self.r,self.request,self.p["approval"],0,result["selection_approval"],confirm=True)
            run.assert_called_once_with("numeric-sort","sort-numeric",self.request["source"],
                 expected_manifest_sha=self.allowed[0]["manifest_sha256"],confirm=True)
            self.assertEqual(out["status"],"operation_finished")
            self.assertFalse(out["correctness_certified"])
    def test_stale_source_or_selection(self):
        _,result=self.select()
        with patch.object(self.r,"run") as run:
            for request,choice,approval,confirm in ((self.request|{"source":"6\n"},0,result["selection_approval"],True),
                 (self.request,1,result["selection_approval"],True),(self.request,0,"f"*64,True),
                 (self.request,0,result["selection_approval"],False)):
                with self.assertRaises(ValueError):
                    g.execute(self.r,request,self.p["approval"],choice,approval,confirm=confirm)
            run.assert_not_called()
    def test_unregistered_or_duplicate_grant(self):
        for allowed in ([self.allowed[0],self.allowed[0]],[self.allowed[0]|{"operation":"unapproved"}],
                        [self.allowed[0]|{"manifest_sha256":"b"*64}]):
            with self.assertRaises(ValueError):g.snapshot(self.r,self.request|{"allowed":allowed})
    def test_registry_replacement_refused(self):
        old=self.r.path
        old.rename(old.with_name("old"))
        self.r.initialize()
        with self.assertRaises((ValueError,OSError)):
            g.select(Model('{"choice":0}'),self.r,self.request,self.p["approval"],confirm_local_disclosure=True)
