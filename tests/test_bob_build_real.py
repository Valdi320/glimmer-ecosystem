import os
import pathlib
import tempfile
import unittest
from glimmer_core import bob_build as b

@unittest.skipUnless(os.environ.get("GLIMMER_BOB_REAL")=="1","Explicit installed Bob opt-in.")
class RealBobBuild(unittest.TestCase):
    def test_build_and_export(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);candidate=root/"candidate.glb";output=root/"final.glb"
            bob=os.environ["GLIMMER_BOB_BINARY"]
            r=b.build("example = box(1, 2, 3, at=(0,0,1.5)) | mat(\"wood\")",bob=bob,candidate=str(candidate),confirm_trusted_runtime=True,confirm_create_candidate=True)
            metrics=r["mesh_inspection"]["parts"][0];self.assertTrue(metrics["watertight"]);self.assertEqual(metrics["volume"],6)
            self.assertEqual(metrics["bbox_min"],[-.5,-1,0]);self.assertEqual(metrics["bbox_max"],[.5,1,3])
            prev=b.preview_export(str(candidate),str(output),r["candidate_sha256"]);self.assertFalse(output.exists())
            x=b.export(str(candidate),str(output),r["candidate_sha256"],prev["approve_sha"],confirm_create=True)
            self.assertEqual(x["status"],"verified_export_created");self.assertEqual(output.read_bytes(),candidate.read_bytes())
            with self.assertRaises(ValueError):
                b.build("piece bad { box(1) }",bob=bob,candidate=str(root/"bad.glb"),confirm_trusted_runtime=True,confirm_create_candidate=True)
            self.assertFalse((root/"bad.glb").exists())
if __name__=="__main__":unittest.main()
