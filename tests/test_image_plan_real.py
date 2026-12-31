import hashlib,os,pathlib,tempfile,unittest
from glimmer_core import image_plan as i
from test_image_plan import DATA
@unittest.skipUnless(os.environ.get("GLIMMER_PNG_REAL")=="1","Optional actual Pillow PNG decoder")
class RealPNG(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=pathlib.Path(self.temp.name)
    def fixture(self,name="test.png",size=512,color="blue",other="yellow",transparent=False):
        from PIL import Image,ImageDraw
        im=Image.new("RGBA" if transparent else "RGB",(size,size),(0,0,0,0) if transparent else color)
        d=ImageDraw.Draw(im)
        for x in range(0,size,32):
            d.rectangle((x,0,x+15,size-1),fill=(255,0,0,0) if transparent else other)
        p=self.root/name;im.save(p,"PNG");return p
    def test_complete_real_decode_and_hash(self):
        p=self.fixture();r=i.verify(DATA,i.plan(DATA)["plan_sha256"],[str(p)],confirm=True)
        self.assertEqual(r["outputs"][0]["sha256"],hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertTrue(r["outputs"][0]["complete_decode"]);self.assertFalse(r["visual_quality_certified"])
    def test_wrong_size_truncation_blank(self):
        from PIL import Image
        p=self.fixture(size=256);bad=self.fixture("incomplete.png");bad.write_bytes(bad.read_bytes()[:-50])
        blank=self.root/"blank.png";Image.new("RGB",(512,512),"white").save(blank)
        transparent=self.fixture("transparent.png",transparent=True)
        for f in (p,bad,blank,transparent):
            with self.subTest(f=f),self.assertRaises((ValueError,OSError,SyntaxError)):
                i.verify(DATA,i.plan(DATA)["plan_sha256"],[str(f)],confirm=True)
    def test_edit_reference_digest_and_unchanged(self):
        ref=self.fixture("ref.png");new=self.fixture("edit.png",color="green",other="red")
        data=DATA|{"mode":"edit","reference_sha256":hashlib.sha256(ref.read_bytes()).hexdigest()}
        approval=i.plan(data)["plan_sha256"]
        self.assertEqual(i.verify(data,approval,[str(new)],reference=str(ref),confirm=True)["status"],"structurally_verified_png_artifacts")
        with self.assertRaises(ValueError):i.verify(data,approval,[str(ref)],reference=str(ref),confirm=True)
        with self.assertRaises(ValueError):i.verify(data,approval,[str(new)],reference=str(new),confirm=True)
    def test_duplicate_content(self):
        p=self.fixture();q=self.root/"duplicate.png";q.write_bytes(p.read_bytes());data=DATA|{"count":2}
        with self.assertRaises(ValueError):i.verify(data,i.plan(data)["plan_sha256"],[str(p),str(q)],confirm=True)
