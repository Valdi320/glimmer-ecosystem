import copy,json,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import semantic_index as idx,semantic_memory as s,session_store,secure_files
V=(1.0,)+ (0.0,)*383
W=(0.0,1.0)+(0.0,)*382
class SemanticIndex(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.store=session_store.Store(self.root/"store");self.store.initialize()
        self.sid=self.store.create([{"role":"user","content":"Motocicleta con batería."},{"role":"assistant","content":"Receta de bizcocho."}])["id"]
        self.p=self.root/"derived.json";self.opts={"session":self.sid,"index":str(self.p),"python_root":"dummy","packages":"dummy","model":"dummy","tokenizer":"dummy","confirm_local_embedding":True}
        self.patch=patch.object(s,"trusted_paths",return_value=("p","k","m","t"));self.patch.start();self.addCleanup(self.patch.stop)
    def build(self,**kw):
        return idx.build(self.store,**(self.opts|{"confirm_create":True,"embed":lambda rows,e:[V,W]}|kw))
    def query(self,expected,**kw):
        return idx.search(self.store,"autonomía",**(self.opts|{"expected_index_sha":expected,"embed":lambda q,e:V}|kw))
    def test_exact_and_no_raw(self):
        b=self.build();r=self.query(b["index_sha256"])
        self.assertNotIn("Motocicleta",self.p.read_text());self.assertNotIn("Receta",self.p.read_text())
        self.assertEqual(self.p.stat().st_mode&0o777,0o600);self.assertEqual(r["hits"][0]["ref"],self.sid+":0")
        self.assertFalse(r["semantic_scores_are_evidence"])
    def test_append_outside_range(self):
        b=self.build();self.store.append(self.sid,[{"role":"user","content":"Nuevo."}],2)
        r=self.query(b["index_sha256"]);self.assertTrue(r["session_changed_since_build"]);self.assertFalse(r["complete_session_scan"])
    def test_changed_source_refused_before_embed(self):
        b=self.build();p=self.store.path/(self.sid+".json");before=p.read_bytes()
        record=json.loads(before);record["messages"][0]["content"]="Changed."
        secure_files.replace(p,before,session_store.pack(record))
        with self.assertRaises(ValueError):self.query(b["index_sha256"],embed=lambda *a:self.fail("embedded changed index"))
    def test_tampering_and_wrong_scope(self):
        b=self.build()
        other=self.store.create([{"role":"user","content":"Other."}])["id"]
        with self.assertRaises(ValueError):self.query(b["index_sha256"],session=other)
        self.p.write_bytes(self.p.read_bytes()+b" ")
        with self.assertRaises(ValueError):self.query(b["index_sha256"])
    def test_no_overwrite_approval(self):
        with self.assertRaises(ValueError):self.build(confirm_create=False)
        b=self.build();raw=self.p.read_bytes()
        with self.assertRaises((ValueError,OSError)):self.build()
        self.assertEqual(raw,self.p.read_bytes())
        with self.assertRaises(ValueError):self.query(b["index_sha256"],confirm_local_embedding=False)
    def test_unknown_vector_rejected(self):
        with self.assertRaises(ValueError):self.build(embed=lambda rows,e:[(0.0,)*384,W])
    def test_batch_query_separate(self):
        def fake(groups,emb,runner):
            self.assertEqual(groups[0],(["q"],[]));self.assertTrue(all(not q for q,p in groups[1:]));return [[V],[V,W]]
        with patch.object(s,"vector_batches",side_effect=fake):
            self.assertEqual(s.inference("q",[{"excerpt":"a"},{"excerpt":"b"}],None),[1.0,0.0])
