"""Opt-in Bob 1.4 asset checks, using synthetic geometry only."""
import os
import pathlib
import tempfile
import unittest
from glimmer_core import bob_asset as b,code_qa
from test_bob_asset import triangle_glb

@unittest.skipUnless(os.environ.get("GLIMMER_BOB_REAL")=="1","Explicit installed Bob opt-in.")
class RealBobAsset(unittest.TestCase):
    def test_closed_and_open(self):
        bob=os.environ["GLIMMER_BOB_BINARY"]
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);(root/"shape.pipe").write_text("cube = box(1, 2, 3)\n")
            phase=code_qa.run_isolated(root,["/opt/bob","eval","--strict","--scene","--out","/work/cube.glb","/work/shape.pipe"],timeout=10,writable=True,bob=b.trusted_bob(bob),label="bob-cube-fixture")
            self.assertEqual(phase["returncode"],0,phase);cube=root/"cube.glb";raw=cube.read_bytes()
            r=b.inspect(str(cube),bob=bob,confirm_trusted_runtime=True)
            self.assertEqual(r["parts"][0]["tris"],12);self.assertEqual(r["parts"][0]["volume"],6)
            self.assertTrue(r["parts"][0]["watertight"]);self.assertEqual(r["parts"][0]["boundary_edges"],0)
            self.assertEqual(cube.read_bytes(),raw)
            triangle=root/"triangle.glb";triangle.write_bytes(triangle_glb())
            t=b.inspect(str(triangle),bob=bob,confirm_trusted_runtime=True)
            self.assertFalse(t["parts"][0]["watertight"]);self.assertEqual(t["parts"][0]["boundary_edges"],3)
            self.assertFalse(t["all_openings_are_defects"])
            triangle.write_bytes(triangle_glb(True))
            with self.assertRaises(ValueError):b.inspect(str(triangle),bob=bob,confirm_trusted_runtime=True)
if __name__=="__main__":unittest.main()
