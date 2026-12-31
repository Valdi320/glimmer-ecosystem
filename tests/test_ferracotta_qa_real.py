import os,pathlib,tempfile,unittest
from glimmer_core import ferracotta_qa as f,bob_asset
@unittest.skipUnless(os.environ.get("GLIMMER_FERRACOTTA_REAL")=="1","Explicit installed Ferracotta opt-in.")
class RealFerracotta(unittest.TestCase):
    def test_edit_digest_and_mesh(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/"creature.glb"
            opts={"ferracotta":os.environ["GLIMMER_FERRACOTTA_BINARY"],"bob":os.environ["GLIMMER_BOB_BINARY"],"candidate":str(p),"confirm_trusted_runtime":True,"confirm_create_candidate":True}
            r=f.generate({"iris_rgb":[40,135,210]},**opts)
            self.assertNotEqual(r["before"]["family_digest"],r["preview_and_export"]["family_digest"])
            self.assertEqual(r["before"]["attachment_count"],r["preview_and_export"]["attachment_count"])
            self.assertEqual(r["preview_and_export"]["iris_rgb"],[40,135,210])
            self.assertEqual(r["before"]["iris_rgb"],[88,149,119])
            self.assertEqual(r["rig_metadata"]["declared_skins"],1)
            self.assertGreaterEqual(r["rig_metadata"]["declared_animation_clips"],2)
            self.assertGreater(sum(x["tris"] for x in r["mesh_inspection"]["parts"]),0)
            self.assertFalse(r["motion_verified"])
            raw,digest=bob_asset.read_asset(str(p))
            self.assertEqual(digest,r["candidate_sha256"])
            with self.assertRaises((ValueError,OSError)):f.generate({},**opts)
            self.assertEqual(raw,p.read_bytes())
