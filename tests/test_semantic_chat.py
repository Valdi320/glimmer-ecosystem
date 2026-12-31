import json,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import context_memory as cm,semantic_memory as s,model_profiles
from glimmer_core.session_store import Store
class Fake:
    def __init__(self,profile,ref):self.profile=profile;self.ref=ref;self.calls=0
    def ask(self,messages,effort):
        self.calls+=1
        return json.dumps({"status":"grounded","answer":"From the recorded message: 47 km.","refs":[self.ref]})
class SemanticChat(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.store=Store(pathlib.Path(self.temp.name)/"store");self.store.initialize()
        self.sid=self.store.create([{"role":"user","content":"Motocicleta acumulador: 47 kilómetros."},{"role":"assistant","content":"Otra cosa."}])["id"]
        self.profile=model_profiles.validate("local",{"kind":"local-api","endpoint":"http://localhost:12345","model":"fictional","stream":False,"reasoning":False,"tools":False})
        self.options={"python_root":"dummy","packages":"dummy","model":"dummy","tokenizer":"dummy","confirm_local_embedding":True}
        original=s.search
        def search(*args,**kw):return original(*args,**kw,embed=lambda q,rows,e:[.9,.7])
        patches=[patch.object(s,"trusted_paths",return_value=("p","k","m","t")),patch.object(s,"search",side_effect=search)]
        for p in patches:p.start();self.addCleanup(p.stop)
        self.fake=Fake(self.profile,self.sid+":0")
    def preview(self,**scope):
        return cm.preview(self.store,"What is the range?","autonomía",self.profile,**({"current":self.sid,"semantic_options":self.options}|scope))
    def ask(self,approval,**scope):
        return cm.answer(self.store,"What is the range?","autonomía",self.profile,approval,self.fake,**({"current":self.sid,"semantic_options":self.options}|scope))
    def test_preview_answer(self):
        p=self.preview();r=self.ask(p["approval"])
        self.assertEqual(p["snapshot"]["match"],"semantic_similarity");self.assertTrue(r["references_validated"])
        self.assertEqual(r["cited_refs"],[self.sid+":0"]);self.assertFalse(r["answer_verified"]);self.assertFalse(r["saved"])
    def test_bad_scope(self):
        other=self.store.create([{"role":"user","content":"Other."}])["id"]
        for opts in ({"allowed":[other]},{"exact":True},{"semantic_options":self.options|{"confirm_local_embedding":False}}):
            with self.subTest(opts=opts),self.assertRaises(ValueError):self.preview(**opts)
    def test_stale_session_refused(self):
        p=self.preview();self.store.append(self.sid,[{"role":"user","content":"Changed"}],2)
        with self.assertRaises(ValueError):self.ask(p["approval"])
        self.assertEqual(self.fake.calls,0)
    def test_wrong_approval(self):
        with self.assertRaises(ValueError):self.ask("0"*64)
        self.assertEqual(self.fake.calls,0)
    def test_model_invented_citation(self):
        p=self.preview();self.fake.ref=self.sid+":1"
        with self.assertRaises(ValueError):self.ask(p["approval"])
    def test_retrieval_options_bound(self):
        p=self.preview()
        with self.assertRaises(ValueError):self.ask(p["approval"],semantic_options=self.options|{"min_score":.85})
