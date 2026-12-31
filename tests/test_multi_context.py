import json,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import context_memory as cm,semantic_multi as multi,semantic_index as idx,semantic_memory as s,session_store,model_profiles
from test_semantic_multi import V,W
from test_context_memory import Fake
class MultiContext(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.store=session_store.Store(self.root/"store");self.store.initialize()
        self.a=self.store.create([{"role":"user","content":"Motocicleta con batería."}])["id"]
        self.b=self.store.create([{"role":"user","content":"Autonomía de 45 kilómetros."}])["id"]
        self.c=self.store.create([{"role":"user","content":"Autonomía excluida."}])["id"]
        self.patch=patch.object(s,"trusted_paths",return_value=("p","k","m","t"));self.patch.start();self.addCleanup(self.patch.stop)
        self.opts={"python_root":"dummy","packages":"dummy","model":"dummy","tokenizer":"dummy","confirm_local_embedding":True}
        self.scope=[]
        for sid in (self.a,self.b,self.c):
            p=self.root/(sid+".json");r=idx.build(self.store,session=sid,index=str(p),confirm_create=True,embed=lambda rows,e:[V],**self.opts)
            if sid!=self.c:self.scope.append({"session":sid,"index":str(p),"index_sha256":r["index_sha256"]})
        self.profile=model_profiles.validate("local",{"kind":"local-api","endpoint":"http://localhost:12345","model":"fictional","stream":False,"reasoning":False,"tools":False})
        self.model=Fake(self.profile)
        real=multi.search
        self.searchpatch=patch.object(multi,"search",side_effect=lambda *a,**kw:real(*a,**kw,embed=lambda q,e:V));self.searchpatch.start();self.addCleanup(self.searchpatch.stop)
    def args(self,**kw):
        return {"current":self.a,"allowed":[self.b],"semantic_options":self.opts|{"multi_scope":self.scope}}|kw
    def preview(self,**kw):return cm.preview(self.store,"¿Cuál era la autonomía?","autonomía",self.profile,**self.args(**kw))
    def ask(self,p,**kw):return cm.answer(self.store,"¿Cuál era la autonomía?","autonomía",self.profile,p["approval"],self.model,**self.args(**kw))
    def test_exact_payload_and_grounded_reference(self):
        p=self.preview();self.assertEqual({x["ref"] for x in p["payload"]["retrieved_evidence"]},{self.a+":0",self.b+":0"})
        self.assertIn("indexed_coverage",p["payload"]);self.assertNotIn(str(self.root),json.dumps(p["payload"]))
        self.assertFalse(self.model.calls)
        def ask(messages,effort):
            self.model.calls.append(messages);return json.dumps({"status":"grounded","answer":"45 kilómetros","refs":[self.b+":0"]})
        self.model.ask=ask;r=self.ask(p)
        self.assertTrue(r["references_validated"]);self.assertFalse(r["answer_verified"]);self.assertEqual(r["cited_refs"],[self.b+":0"])
        self.assertEqual(json.loads(self.model.calls[0][1]["content"]),p["payload"])
        self.assertNotIn(self.c,json.dumps(self.model.calls))
    def test_scope_and_roles_refused(self):
        for kw in ({"allowed":[]},{"allowed":[self.c]},{"role":"user"},{"semantic_options":self.opts|{"multi_scope":[self.scope[0],self.scope[0]]}}):
            with self.assertRaises(ValueError):self.preview(**kw)
        self.assertFalse(self.model.calls)
    def test_append_changes_approval(self):
        p=self.preview();self.store.append(self.b,[{"role":"assistant","content":"Nuevo."}],1)
        with self.assertRaises(ValueError):self.ask(p)
        self.assertFalse(self.model.calls)
        q=self.preview()
        self.assertFalse(next(x for x in q["payload"]["indexed_coverage"] if x["session"]==self.b)["complete_session_scan"])
    def test_unapproved_ref_rejected(self):
        p=self.preview();self.model.ask=lambda *a,**kw:json.dumps({"status":"grounded","answer":"invented","refs":[self.c+":0"]})
        with self.assertRaises(ValueError):self.ask(p)
    def test_tamper_second_index(self):
        p=self.preview();f=pathlib.Path(self.scope[1]["index"]);f.write_bytes(f.read_bytes()+b" ")
        with self.assertRaises(ValueError):self.ask(p)
        self.assertFalse(self.model.calls)

    def test_cli_scope_file_matches_query_and_is_private(self):
        import contextlib,io
        p=self.root/"scope.json";p.write_text(json.dumps({"query":"autonomía","scope":self.scope}));p.chmod(0o600)
        args=["preview","--store",str(self.store.path),"--session",self.a,"--allow-session",self.b,"--memory-query","autonomía","--endpoint","http://localhost:12345","--model","fictional","--semantic-python-root","dummy","--semantic-packages","dummy","--semantic-model","dummy","--semantic-tokenizer","dummy","--confirm-local-embedding","--semantic-scope-file",str(p)]
        with patch.object(cm,"bounded_input",return_value="Question"),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cm.main(args),0)
            p.write_text(json.dumps({"query":"other","scope":self.scope}));self.assertEqual(cm.main(args),2)
            p.write_text(json.dumps({"query":"autonomía","scope":self.scope}));p.chmod(0o644);self.assertEqual(cm.main(args),2)
