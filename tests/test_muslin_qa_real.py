import os,pathlib,tempfile,unittest
from glimmer_core import muslin_qa as m,bob_asset
@unittest.skipUnless(os.environ.get("GLIMMER_MUSLIN_REAL")=="1","Explicit installed Muslin opt-in.")
class RealMuslin(unittest.TestCase):
    def test_template_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/"shirt.glb"
            opts={"muslin":os.environ["GLIMMER_MUSLIN_BINARY"],"bob":os.environ["GLIMMER_BOB_BINARY"],"candidate":str(p),"confirm_trusted_runtime":True,"confirm_create_candidate":True}
            r=m.generate({},**opts)
            self.assertEqual(r["piece_count"],4)
            self.assertEqual(r["simulation"]["fabric"],"cotton_poplin")
            self.assertEqual(r["simulation"]["body_size"],"medium")
            self.assertEqual(r["simulation"]["sewing_relation_count"],10)
            self.assertEqual(r["simulation"]["triangle_count"],sum(x["tris"] for x in r["mesh_inspection"]["parts"]))
            self.assertFalse(r["wearable_motion_verified"])
            self.assertFalse(r["visual_quality_certified"])
            self.assertGreater(sum(x["boundary_edges"] for x in r["mesh_inspection"]["parts"]),0)
            raw,digest=bob_asset.read_asset(str(p))
            self.assertEqual(r["candidate_sha256"],digest)
            with self.assertRaises((ValueError,OSError)):m.generate({},**opts)
            self.assertEqual(raw,p.read_bytes())
