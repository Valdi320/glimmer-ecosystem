import base64,json,pathlib,struct,tempfile,unittest
from unittest.mock import patch
from glimmer_core import semantic_memory as s,memory_search,session_store
class SemanticMemory(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.store=session_store.Store(pathlib.Path(self.temp.name)/"store");self.store.initialize()
        self.r=self.store.create([{"role":"user","content":"Motocicleta con batería."},{"role":"assistant","content":"Receta de bizcocho."},{"role":"user","content":"No indexes esta nota privada."}])
    def search(self,embed,**kw):
        opts={"session":self.r["id"],"python_root":"dummy","packages":"dummy","model":"dummy","tokenizer":"dummy","confirm_local_embedding":True,"embed":embed};opts.update(kw)
        with patch.object(s,"trusted_paths",return_value=("p","k","m","t")):
            return s.search(self.store,"autonomía de moto",**opts)
    def test_scoped_exact_source_and_filtered(self):
        def embed(q,rows,emb):
            self.assertEqual(len(rows),2);self.assertNotIn("privada",str(rows));return [.9,.7]
        r=self.search(embed);self.assertEqual(len(r["hits"]),1);h=r["hits"][0]
        self.assertEqual(memory_search.source(self.store,h["ref"],h["sha256"])["text"],h["excerpt"])
        self.assertFalse(r["semantic_scores_are_evidence"]);self.assertFalse(r["derived_index_persisted"])
    def test_role_filter(self):
        r=self.search(lambda q,rows,e:[.9]*len(rows),role="user")
        self.assertTrue(all(x["role"]=="user" for x in r["hits"]))
    def test_invalid_queries(self):
        for q in ("", "password de ejemplo", "x"*241):
            with self.assertRaises(ValueError):s.query_ok(q)
    def test_approval_and_scope(self):
        for opts in ({"confirm_local_embedding":False},{"session":"invalid"},{"start":-1},{"end":1000},{"limit":11}):
            with self.subTest(opts=opts),self.assertRaises(ValueError):self.search(lambda *a:[],**opts)
    def test_stale_session_refused(self):
        def embed(q,rows,e):
            self.store.append(self.r["id"],[{"role":"user","content":"Nueva pregunta"}],3);return [.9]*len(rows)
        with self.assertRaises(ValueError):self.search(embed)
    def test_invalid_scores(self):
        for scores in ([.9],[float("nan"),.9],[2,.9]):
            with self.subTest(scores=scores),self.assertRaises(ValueError):self.search(lambda *a:scores)
    def test_vector_shape_and_norm(self):
        good=base64.b64encode(struct.pack("<384f",1,*([0]*383))).decode()
        self.assertEqual(s.vec(good)[0],1)
        for bad in ("invalid",base64.b64encode(struct.pack("<384f",0,*([0]*383))).decode(),base64.b64encode(struct.pack("<384f",float("nan"),*([0]*383))).decode()):
            with self.assertRaises(ValueError):s.vec(bad)
    def test_wrong_provider(self):
        with self.assertRaises(ValueError):s.normalize(json.dumps({"vectors":[],"dims":384,"provider":"CUDAExecutionProvider","elapsed_s":0.1}),0)
