import os,json,pathlib,tempfile,time,unittest
from unittest.mock import patch
from glimmer_core import semantic_index as idx,semantic_memory as s,session_store,secure_files
V=(1.0,)+(0.0,)*383
W=(0.0,1.0)+(0.0,)*382
class IncrementalIndex(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.store=session_store.Store(self.root/"store");self.store.initialize()
        self.sid=self.store.create([{"role":"user","content":"Motocicleta con batería."},{"role":"assistant","content":"Receta de bizcocho."}])["id"]
        self.p=self.root/"old.json";self.out=self.root/"new.json"
        self.opts={"session":self.sid,"index":str(self.p),"python_root":"dummy","packages":"dummy","model":"dummy","tokenizer":"dummy","confirm_local_embedding":True,"confirm_create":True}
        self.patch=patch.object(s,"trusted_paths",return_value=("p","k","m","t"));self.patch.start();self.addCleanup(self.patch.stop)
    def build(self,**kw):
        b=idx.build(self.store,**(self.opts|{"embed":lambda rows,e:[V]*len(rows)}|kw));self.sha=b["index_sha256"];self.old=self.p.read_bytes()
    def append(self,role="user",content="Nuevos 45 kilómetros."):
        self.store.append(self.sid,[{"role":role,"content":content}],2)
    def extend(self,**kw):
        return idx.extend(self.store,**(self.opts|{"expected_index_sha":self.sha,"destination":str(self.out),"end":3,"embed":lambda rows,e:[W]*len(rows)}|kw))
    def test_only_new_chunks_and_readable_by_existing_search(self):
        self.build();self.append();calls=[]
        def embed(rows,e):
            calls.extend(rows);return [W]*len(rows)
        with patch.object(s,"BATCH",2):r=self.extend(embed=embed)
        self.assertEqual(len(calls),1);self.assertEqual(calls[0]["ref"],self.sid+":2")
        self.assertEqual((r["reused_chunks"],r["newly_embedded_chunks"]),(2,1))
        self.assertEqual(self.p.read_bytes(),self.old)
        old=json.loads(self.old);new=json.loads(self.out.read_bytes())
        self.assertEqual(new["rows"][:2],old["rows"])
        self.assertNotIn("kilómetros",self.out.read_text())
        qopts={k:v for k,v in self.opts.items() if k not in ("confirm_create","index")}
        x=idx.search(self.store,"distancia",**qopts,index=str(self.out),expected_index_sha=r["index_sha256"],embed=lambda q,e:W,limit=1,min_score=0)
        self.assertEqual(x["hits"][0]["ref"],self.sid+":2")
        self.assertTrue(x["complete_session_scan"])
    def test_partial_batch_must_be_recomputed_with_append(self):
        self.build();self.append();calls=[]
        def embed(rows,e):
            calls.extend(rows);return [W]*len(rows)
        r=self.extend(embed=embed)
        self.assertEqual((r["reused_chunks"],r["reembedded_tail_chunks"],r["embedded_chunks"]),(0,2,3))
        self.assertEqual([x["ref"] for x in calls],[self.sid+":0",self.sid+":1",self.sid+":2"])
    def test_role_filtered_no_new_vectors(self):
        self.build(role="user");self.append("assistant","Una nota nueva.")
        r=self.extend(embed=lambda *a:self.fail("No role-matching new chunks."))
        self.assertEqual((r["reused_chunks"],r["newly_embedded_chunks"]),(1,0))
        self.assertEqual(json.loads(self.old)["rows"],json.loads(self.out.read_text())["rows"])
    def test_stale_old_source_refused_before_embed(self):
        self.build();self.append();p=self.store.path/(self.sid+".json");before=p.read_bytes()
        record=json.loads(before);record["messages"][0]["content"]="Changed."
        secure_files.replace(p,before,session_store.pack(record))
        with self.assertRaises(ValueError):self.extend(embed=lambda *a:self.fail("stale prefix embedded"))
        self.assertFalse(self.out.exists());self.assertEqual(self.p.read_bytes(),self.old)
    def test_tampered_index_and_wrong_session(self):
        self.build();self.append()
        other=self.store.create([{"role":"user","content":"Distinct."}])["id"]
        with self.assertRaises(ValueError):self.extend(session=other)
        self.p.write_bytes(self.old+b" ")
        with self.assertRaises(ValueError):self.extend()
        self.assertFalse(self.out.exists())
    def test_destination_exists_and_permissions(self):
        self.build();self.append()
        with self.assertRaises(ValueError):self.extend(destination=str(self.p))
        for kw in ({"confirm_create":False},{"confirm_local_embedding":False},{"end":2},{"end":97}):
            with self.assertRaises(ValueError):self.extend(**kw)
        self.out.write_bytes(b"untouched")
        with self.assertRaises((ValueError,OSError)):self.extend(embed=lambda *a:self.fail("existing destination"))
        self.assertEqual(self.out.read_bytes(),b"untouched")
    def test_race_append_while_embedding(self):
        self.build();self.append()
        def embed(rows,e):
            self.store.append(self.sid,[{"role":"user","content":"Racing append."}],3)
            return [W]*len(rows)
        with self.assertRaises(ValueError):self.extend(embed=embed)
        self.assertFalse(self.out.exists());self.assertEqual(self.p.read_bytes(),self.old)
    def test_race_tamper_index_while_embedding(self):
        self.build();self.append()
        def embed(rows,e):
            self.p.write_bytes(self.old+b" ")
            return [W]*len(rows)
        with self.assertRaises(ValueError):self.extend(embed=embed)
        self.assertFalse(self.out.exists())
    def test_race_embedding_runtime_change(self):
        self.build();self.append()
        def embed(rows,e):
            self.patch.stop()
            self.patch=patch.object(s,"trusted_paths",return_value=("p","k","changed","t"));self.patch.start();self.addCleanup(self.patch.stop)
            return [W]*len(rows)
        with self.assertRaises(ValueError):self.extend(embed=embed)
        self.assertFalse(self.out.exists())
    def test_nonzero_start_preserved(self):
        self.build(start=1,end=2);self.append()
        result=self.extend();self.assertEqual(result["range"],[1,3]);self.assertEqual(result["reused_chunks"],0);self.assertEqual(result["reembedded_tail_chunks"],1)
    def test_malformed_new_vectors(self):
        self.build();self.append()
        with self.assertRaises(ValueError):self.extend(embed=lambda *a:[])
        self.assertFalse(self.out.exists())

@unittest.skipUnless(os.environ.get("GLIMMER_E5_REAL")=="1","Explicit trusted E5 CPU opt-in.")
class RealIncrementalIndex(unittest.TestCase):
    def test_incremental_reuses_vectors_and_matches_fresh(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);st=session_store.Store(root/"sessions");st.initialize()
            texts=["La receta del bizcocho usa harina y huevos."]*12
            sid=st.create([{"role":"user","content":t} for t in texts])["id"]
            opts={"session":sid,"python_root":os.environ["GLIMMER_E5_PYTHON"],"packages":os.environ["GLIMMER_E5_PACKAGES"],"model":os.environ["GLIMMER_E5_MODEL"],"tokenizer":os.environ["GLIMMER_E5_TOKENIZER"],"confirm_local_embedding":True}
            first=root/"first.json";extended=root/"extended.json";fresh=root/"fresh.json"
            b=idx.build(st,index=str(first),confirm_create=True,**opts);original=first.read_bytes()
            st.append(sid,[{"role":"user","content":"La motocicleta batería recorre 47 km con una carga."}],12)
            started=time.monotonic();ext=idx.extend(st,index=str(first),expected_index_sha=b["index_sha256"],destination=str(extended),end=13,confirm_create=True,**opts);elapsed=time.monotonic()-started
            started=time.monotonic();f=idx.build(st,index=str(fresh),confirm_create=True,**opts);full_time=time.monotonic()-started
            self.assertEqual((ext["reused_chunks"],ext["newly_embedded_chunks"],ext["reembedded_tail_chunks"],ext["embedded_chunks"]),(10,1,2,3))
            self.assertEqual(first.read_bytes(),original)
            a=json.loads(extended.read_text());z=json.loads(fresh.read_text())
            self.assertEqual(a["rows"][:10],json.loads(original)["rows"][:10])
            for left,right in zip(a["rows"],z["rows"]):
                self.assertEqual({k:v for k,v in left.items() if k!="vector"},{k:v for k,v in right.items() if k!="vector"})
                self.assertLess(max(abs(x-y) for x,y in zip(s.vec(left["vector"]),s.vec(right["vector"]))),1e-4)
            q="¿Qué alcance tiene el vehículo eléctrico?"
            x=idx.search(st,q,index=str(extended),expected_index_sha=ext["index_sha256"],limit=1,min_score=0,**opts)
            y=idx.search(st,q,index=str(fresh),expected_index_sha=f["index_sha256"],limit=1,min_score=0,**opts)
            self.assertEqual(x["hits"][0]["ref"],sid+":12");self.assertEqual(y["hits"][0]["ref"],sid+":12")
            self.assertAlmostEqual(x["hits"][0]["semantic_score"],y["hits"][0]["semantic_score"],5)
            print("REAL_INCREMENTAL_E5",ext["reused_chunks"],ext["newly_embedded_chunks"],ext["reembedded_tail_chunks"],round(elapsed,3),round(full_time,3))

    def test_large_complete_batches_reuse(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);st=session_store.Store(root/"sessions");st.initialize()
            texts=[f"Registro de repostería {i}: la receta del bizcocho usa harina y huevos, y se hornea lentamente." for i in range(80)]
            sid=st.create([{"role":"user","content":t} for t in texts])["id"]
            opts={"session":sid,"python_root":os.environ["GLIMMER_E5_PYTHON"],"packages":os.environ["GLIMMER_E5_PACKAGES"],"model":os.environ["GLIMMER_E5_MODEL"],"tokenizer":os.environ["GLIMMER_E5_TOKENIZER"],"confirm_local_embedding":True}
            first=root/"first.json";extended=root/"extended.json";fresh=root/"fresh.json"
            b=idx.build(st,index=str(first),confirm_create=True,**opts);original=first.read_bytes()
            st.append(sid,[{"role":"user","content":"La motocicleta batería recorre 47 km con una carga."}],80)
            started=time.monotonic();ext=idx.extend(st,index=str(first),expected_index_sha=b["index_sha256"],destination=str(extended),end=81,confirm_create=True,**opts);elapsed=time.monotonic()-started
            started=time.monotonic();f=idx.build(st,index=str(fresh),confirm_create=True,**opts);full_time=time.monotonic()-started
            self.assertEqual((ext["reused_chunks"],ext["embedded_chunks"]),(80,1))
            self.assertEqual(first.read_bytes(),original)
            a=json.loads(extended.read_text());z=json.loads(fresh.read_text())
            self.assertEqual(a["rows"][:80],json.loads(original)["rows"])
            for left,right in zip(a["rows"],z["rows"]):
                self.assertEqual({k:v for k,v in left.items() if k!="vector"},{k:v for k,v in right.items() if k!="vector"})
                self.assertLess(max(abs(x-y) for x,y in zip(s.vec(left["vector"]),s.vec(right["vector"]))),1e-4)
            self.assertEqual(ext["chunks"],81)
            print("REAL_INCREMENTAL_E5_LARGE",ext["reused_chunks"],ext["embedded_chunks"],round(elapsed,3),round(full_time,3))
