import json,os,pathlib,tempfile,unittest
from glimmer_core import context_memory as cm,model_profiles,session_store
class FixedModel:
    def __init__(self,profile,ref):self.profile=profile;self.ref=ref
    def ask(self,messages,effort):return json.dumps({"status":"grounded","answer":"47 km.","refs":[self.ref]})
@unittest.skipUnless(os.environ.get("GLIMMER_E5_REAL")=="1","Explicit trusted E5 CPU opt-in.")
class RealSemanticChat(unittest.TestCase):
    def test_real_preview_revalidation(self):
        with tempfile.TemporaryDirectory() as td:
            store=session_store.Store(pathlib.Path(td)/"sessions");store.initialize()
            sid=store.create([{"role":"user","content":"La motocicleta batería recorre 47 km con una carga."},{"role":"assistant","content":"Receta de bizcocho."}])["id"]
            profile=model_profiles.validate("local",{"kind":"local-api","endpoint":"http://localhost:12345","model":"fictional","stream":False,"reasoning":False,"tools":False})
            opts={"current":sid,"semantic_options":{"python_root":os.environ["GLIMMER_E5_PYTHON"],"packages":os.environ["GLIMMER_E5_PACKAGES"],"model":os.environ["GLIMMER_E5_MODEL"],"tokenizer":os.environ["GLIMMER_E5_TOKENIZER"],"confirm_local_embedding":True,"min_score":.78}}
            p=cm.preview(store,"What range?","autonomía de moto eléctrica",profile,**opts)
            self.assertEqual(p["snapshot"]["hits"][0]["ref"],sid+":0")
            r=cm.answer(store,"What range?","autonomía de moto eléctrica",profile,p["approval"],FixedModel(profile,sid+":0"),**opts)
            self.assertTrue(r["references_validated"])
