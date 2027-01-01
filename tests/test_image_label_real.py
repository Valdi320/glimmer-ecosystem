"""Optional actual system renderer in the production offline sandbox."""
import hashlib,os,pathlib,tempfile,unittest,subprocess,json
from glimmer_core import image_label as m,image_label_pixels as p
from test_image_label_pixels import fixture

@unittest.skipUnless(os.environ.get("GLIMMER_IMAGE_LABEL_REAL")=="1","Configured real ImageMagick sandbox")
class RealLabel(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name).resolve()
        source=self.root/"source.png";source.write_bytes(fixture(320,140,4)[0]);self.original=source.read_bytes()
        font=os.environ["GLIMMER_IMAGE_LABEL_FONT"]
        sha=lambda path:hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()
        self.spec=dict(root=str(self.root),source="source.png",destination="result.png",rectangle=[30,25,260,90],text="CIERRA LA BOCA\nCafé, acción, ñ",pointsize=22,foreground="#112233",background="#FADDA1",engine_sha256=sha(m.ENGINE),font=font,font_sha256=sha(font))
    def test_real_render_and_approval_preserve_every_outside_pixel(self):
        rev=m.preview(self.spec)
        self.assertEqual(rev,m.preview(self.spec));self.assertFalse((self.root/"result.png").exists())
        out=m.apply(self.spec,rev["approval"],confirm=True)
        self.assertEqual(out["status"],"label_created");self.assertEqual(out["details"]["outside_pixels_changed"],0)
        final=p.decode((self.root/"result.png").read_bytes())[2];old=p.decode(self.original)[2]
        for y in range(140):
            for x in range(320):
                i=(y*320+x)*4
                if not (30<=x<290 and 25<=y<115):self.assertEqual(old[i:i+4],final[i:i+4])
        self.assertGreater(final.count(bytes.fromhex("112233ff")),20)
        self.assertEqual((self.root/"source.png").read_bytes(),self.original)
    def test_real_cli_roundtrip_rgb(self):
        source=self.root/"source.png";source.write_bytes(fixture(320,140,3)[0]);original=source.read_bytes()
        exe=pathlib.Path(__file__).resolve().parents[1]/"glimmer"
        def run(*args):
            return subprocess.run([str(exe),"image-label",*args],input=json.dumps(self.spec),text=True,capture_output=True,timeout=40)
        rev=run("preview");self.assertEqual(rev.returncode,0,rev.stderr)
        result=run("apply","--approve",json.loads(rev.stdout)["approval"],"--confirm-write")
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)["details"]["outside_pixels_changed"],0)
        self.assertEqual(source.read_bytes(),original)
    def test_real_invalid_fit_no_write(self):
        v=dict(self.spec,rectangle=[1,1,5,5])
        with self.assertRaises(ValueError):m.preview(v)
        self.assertFalse((self.root/"result.png").exists())
