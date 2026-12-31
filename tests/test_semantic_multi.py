import os,json,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import semantic_multi as m,semantic_index as idx,semantic_memory as s,session_store,secure_files,memory_search
V=(1.0,)+(0.0,)*383
W=(0.0,1.0)+(0.0,)*382
class Multi(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.store=session_store.Store(self.root/"store");self.store.initialize()
        self.a=self.store.create([{"role":"user","content":"Motocicleta con batería."},{"role":"assistant","content":"Receta de bizcocho."}])["id"]
        self.b=self.store.create([{"role":"user","content":"Autonomía de 45 kilómetros."},{"role":"assistant","content":"Marte rojo."}])["id"]
        self.c=self.store.create([{"role":"user","content":"Autonomía excluida."}])["id"]
        self.patch=patch.object(s,"trusted_paths",return_value=("p","k","m","t"));self.patch.start();self.addCleanup(self.patch.stop)
        self.opts={"python_root":"dummy","packages":"dummy","model":"dummy","tokenizer":"dummy","confirm_local_embedding":True}
        self.scope=[]
        for sid,vecs in ((self.a,[V,W]),(self.b,[V,W]),(self.c,[V])):
            p=self.root/(sid+".json");r=idx.build(self.store,session=sid,index=str(p),confirm_create=True,embed=lambda rows,e,v=vecs:v,**self.opts)
            if sid!=self.c:self.scope.append({"session":sid,"index":str(p),"index_sha256":r["index_sha256"]})
    def query(self,**kw):
        return m.search(self.store,"autonomía",**(self.opts|{"scope":self.scope,"embed":lambda q,e:V}|kw))
    def test_hybrid_ranking_and_single_embedding(self):
        calls=[]
        r=self.query(embed=lambda q,e:(calls.append(q) or V))
        self.assertEqual(len(calls),1);self.assertEqual(r["query_embedding_count"],1)
        self.assertEqual(r["hits"][0]["ref"],self.b+":0");self.assertEqual(r["hits"][0]["retrieval"],["semantic","lexical"])
        self.assertEqual({x["ref"] for x in r["hits"]},{self.a+":0",self.b+":0"})
        self.assertEqual(r["chunks_considered"],4);self.assertFalse(r["full_history_sent"])
        for h in r["hits"]:self.assertEqual(memory_search.source(self.store,h["ref"],h["sha256"])["text"],h["excerpt"])
    def test_lexical_below_semantic_threshold(self):
        r=self.query(embed=lambda q,e:W,min_score=.99)
        self.assertIn(self.b+":0",{x["ref"] for x in r["hits"]})
        h=next(x for x in r["hits"] if x["ref"]==self.b+":0")
        self.assertEqual(h["retrieval"],["lexical"]);self.assertEqual(h["semantic_score"],0.0)
    def test_append_outside_range(self):
        self.store.append(self.b,[{"role":"user","content":"Autonomía nueva."}],2)
        r=self.query();state=next(x for x in r["scope"] if x["session"]==self.b)
        self.assertFalse(state["complete_session_scan"]);self.assertTrue(state["session_changed_since_build"])
        self.assertNotIn(self.b+":2",{x["ref"] for x in r["hits"]})
    def change(self,sid):
        p=self.store.path/(sid+".json");before=p.read_bytes()
        record=json.loads(before);record["messages"][0]["content"]="Changed."
        secure_files.replace(p,before,session_store.pack(record))
    def test_stale_second_rejected_before_embedding(self):
        self.change(self.b)
        with self.assertRaises(ValueError):self.query(embed=lambda *a:self.fail("embedded stale index"))
    def test_race_in_different_session(self):
        def changed(*a):
            self.change(self.b);return V
        with self.assertRaises(ValueError):self.query(embed=changed)
    def test_index_tamper_and_duplicate(self):
        with self.assertRaises(ValueError):self.query(scope=[self.scope[0],self.scope[0]])
        p=pathlib.Path(self.scope[1]["index"]);p.write_bytes(p.read_bytes()+b" ")
        with self.assertRaises(ValueError):self.query(embed=lambda *a:self.fail("embedded tampered index"))
    def test_approval_scope_and_limit(self):
        with self.assertRaises(ValueError):self.query(confirm_local_embedding=False)
        self.assertEqual(len(self.query(limit=1)["hits"]),1)
        r=self.query(mode="semantic");self.assertTrue(all(x["retrieval"]==["semantic"] for x in r["hits"]))
        with self.assertRaises(ValueError):self.query(mode="semantic",exact=True)

@unittest.skipUnless(os.environ.get("GLIMMER_E5_REAL")=="1","Explicit trusted E5 CPU opt-in.")
class RealMulti(unittest.TestCase):
    def test_real_bilingual_two_sessions(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);store=session_store.Store(root/"sessions");store.initialize()
            texts=["La motocicleta batería recorre 45 km con una carga.","La receta del bizcocho usa harina y huevos."]
            opts={"python_root":os.environ["GLIMMER_E5_PYTHON"],"packages":os.environ["GLIMMER_E5_PACKAGES"],"model":os.environ["GLIMMER_E5_MODEL"],"tokenizer":os.environ["GLIMMER_E5_TOKENIZER"],"confirm_local_embedding":True}
            scope=[]
            for n,text in enumerate(texts):
                sid=store.create([{"role":"user","content":text}])["id"]
                p=root/("index"+str(n)+".json");r=idx.build(store,session=sid,index=str(p),confirm_create=True,**opts)
                scope.append({"session":sid,"index":str(p),"index_sha256":r["index_sha256"]})
            excluded=store.create([{"role":"user","content":"La motocicleta eléctrica tiene gran autonomía."}])["id"]
            r=m.search(store,"Where did we discuss electric motorcycle battery range?",scope=scope,mode="semantic",min_score=0,**opts)
            self.assertEqual(r["hits"][0]["ref"],scope[0]["session"]+":0",r)
            self.assertTrue(all(not x["ref"].startswith(excluded) for x in r["hits"]))
            self.assertEqual(r["query_embedding_count"],1)
            r=m.search(store,"motocicleta batería",scope=scope,min_score=0,**opts)
            self.assertEqual(r["hits"][0]["ref"],scope[0]["session"]+":0",r)
            self.assertIn("lexical",r["hits"][0]["retrieval"])
