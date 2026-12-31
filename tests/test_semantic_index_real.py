import os,pathlib,tempfile,unittest
from glimmer_core import semantic_index as idx,semantic_memory as s,session_store
@unittest.skipUnless(os.environ.get("GLIMMER_E5_REAL")=="1","Explicit trusted E5 CPU opt-in.")
class RealSemanticIndex(unittest.TestCase):
    def test_batched_cache_and_live_agree(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);st=session_store.Store(root/"sessions");st.initialize()
            texts=["La receta del bizcocho usa harina y huevos."]*12+["La motocicleta batería recorre 47 km con una carga."]
            rec=st.create([{"role":"user","content":t} for t in texts]);sid=rec["id"]
            opts={"session":sid,"python_root":os.environ["GLIMMER_E5_PYTHON"],"packages":os.environ["GLIMMER_E5_PACKAGES"],"model":os.environ["GLIMMER_E5_MODEL"],"tokenizer":os.environ["GLIMMER_E5_TOKENIZER"],"confirm_local_embedding":True}
            b=idx.build(st,index=str(root/"index.json"),confirm_create=True,**opts);q="¿Qué alcance tiene el vehículo eléctrico?"
            a=s.search(st,q,limit=1,min_score=0,**opts);z=idx.search(st,q,index=str(root/"index.json"),expected_index_sha=b["index_sha256"],limit=1,min_score=0,**opts)
            self.assertEqual(a["hits"],z["hits"])
            self.assertEqual(z["hits"][0]["ref"],sid+":12")

    def test_cached_chat_approval_and_append(self):
        import json
        from glimmer_core import context_memory as cm,model_profiles
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td);st=session_store.Store(root/"sessions");st.initialize()
            sid=st.create([{"role":"user","content":"La motocicleta batería recorre 47 km con una carga."},{"role":"assistant","content":"Receta de bizcocho."}])["id"]
            opts={"python_root":os.environ["GLIMMER_E5_PYTHON"],"packages":os.environ["GLIMMER_E5_PACKAGES"],"model":os.environ["GLIMMER_E5_MODEL"],"tokenizer":os.environ["GLIMMER_E5_TOKENIZER"],"confirm_local_embedding":True}
            b=idx.build(st,session=sid,index=str(root/"index.json"),confirm_create=True,**opts)
            scope={"current":sid,"semantic_options":opts|{"index":str(root/"index.json"),"expected_index_sha":b["index_sha256"],"min_score":0.0},"max_hits":1}
            profile=model_profiles.validate("local",{"kind":"local-api","endpoint":"http://localhost:12345","model":"fictional","stream":False,"reasoning":False,"tools":False})
            class Model:
                def __init__(self):self.profile=profile;self.calls=0
                def ask(self,messages,effort):self.calls+=1;return json.dumps({"status":"grounded","answer":"47 km","refs":[sid+":0"]})
            m=Model();p=cm.preview(st,"Range?","autonomía de moto",profile,**scope)
            r=cm.answer(st,"Range?","autonomía de moto",profile,p["approval"],m,**scope)
            self.assertTrue(r["references_validated"])
            st.append(sid,[{"role":"user","content":"Nueva entrada."}],2)
            with self.assertRaises(ValueError):cm.answer(st,"Range?","autonomía de moto",profile,p["approval"],m,**scope)
            self.assertEqual(m.calls,1)
