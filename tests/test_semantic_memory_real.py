import os,pathlib,tempfile,unittest
from glimmer_core import semantic_memory as s,session_store,memory_search
@unittest.skipUnless(os.environ.get("GLIMMER_E5_REAL")=="1","Explicit trusted E5 CPU opt-in.")
class RealSemanticMemory(unittest.TestCase):
    def test_real_bilingual_retrieval(self):
        with tempfile.TemporaryDirectory() as td:
            store=session_store.Store(pathlib.Path(td)/"sessions");store.initialize()
            r=store.create([{"role":"user","content":"La motocicleta batería recorre 45 km con una carga."},{"role":"assistant","content":"La receta del bizcocho usa harina y huevos."},{"role":"user","content":"El planeta Marte es rojo."}])
            opts={"session":r["id"],"python_root":os.environ["GLIMMER_E5_PYTHON"],"packages":os.environ["GLIMMER_E5_PACKAGES"],"model":os.environ["GLIMMER_E5_MODEL"],"tokenizer":os.environ["GLIMMER_E5_TOKENIZER"],"confirm_local_embedding":True,"min_score":0.0}
            for q in ("¿Dónde tratamos la autonomía de una moto eléctrica?","Where did we discuss electric motorcycle battery range?"):
                x=s.search(store,q,**opts);self.assertEqual(x["provider"],"CPUExecutionProvider")
                h=x["hits"][0];self.assertTrue(h["ref"].endswith(":0"),x)
                self.assertEqual(memory_search.source(store,h["ref"],h["sha256"])["text"],h["excerpt"])
                self.assertFalse(x["derived_index_persisted"])
