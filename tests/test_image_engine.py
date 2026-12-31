import hashlib, pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import image_engine as e,image_plan
from test_image_plan import DATA

class ImageEngine(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.engine=self.root/"engine";self.engine.mkdir()
        (self.engine/"sd-cli").write_bytes(b"fake engine");(self.engine/"sd-cli").chmod(0o700)
        (self.engine/"lib.so").write_bytes(b"fake library")
        h=hashlib.sha256()
        for p in sorted(self.engine.iterdir()):h.update(p.name.encode()+b"\0"+hashlib.sha256(p.read_bytes()).digest())
        self.config={"engine":str(self.engine),"engine_sha256":h.hexdigest(),"weights":[]}
        for name in ("diffusion.gguf","encoder.gguf","vae.safetensors"):
            p=self.root/name;p.write_bytes(name.encode())
            self.config["weights"].append({"path":str(p),"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
    def test_owner_pinned_bundle(self):
        bundle=e.configuration(self.config);e.unchanged(bundle)
        (self.engine/"lib.so").write_bytes(b"changed")
        with self.assertRaises(ValueError):e.unchanged(bundle)
    def test_wrong_hash(self):
        with self.assertRaises(ValueError):e.configuration(self.config|{"engine_sha256":"a"*64})
        bad=self.config["weights"][0]|{"sha256":"a"*64}
        with self.assertRaises(ValueError):e.configuration(self.config|{"weights":[bad,*self.config["weights"][1:]]})
    def test_reject_engine_symlink(self):
        (self.engine/"link").symlink_to(self.root/"diffusion.gguf")
        with self.assertRaises(ValueError):e.configuration(self.config)
    def test_fixed_argv(self):
        p=image_plan.plan(DATA);bundle=e.configuration(self.config)
        args=e.command(p,bundle,self.root/"out",("/dev/nvidia0","/dev/dri/renderD128"))
        self.assertIn("--unshare-all",args);self.assertIn("--clearenv",args);self.assertIn("--die-with-parent",args)
        self.assertEqual(args[args.index("-p")+1],p["prompt"])
        self.assertIn("flux2",args);self.assertNotIn("--share-net",args)
        self.assertNotIn(str(pathlib.Path.home()),args)
        self.assertEqual(args[-2:],["--batch-count","1"])
        z=image_plan.plan(DATA|{"visible_text":["HELLO"]});zargs=e.command(z,bundle,self.root/"out",())
        self.assertNotIn("flux2",zargs);self.assertEqual(zargs[zargs.index("--steps")+1],"8")
    def test_approval_and_single_output(self):
        p=image_plan.plan(DATA)
        with patch.object(e,"configuration") as pin:
            for data,approval,confirm in ((DATA,p["plan_sha256"],False),(DATA,"bad",True),
                                         (DATA|{"count":2},image_plan.plan(DATA|{"count":2})["plan_sha256"],True)):
                with self.assertRaises(ValueError):e.generate(data,approval,self.config,state=str(self.root),candidate=str(self.root/"out.png"),confirm=confirm)
            pin.assert_not_called()
    def test_no_overwrite_preflight(self):
        dest=self.root/"out.png";dest.write_bytes(b"original")
        p=image_plan.plan(DATA)
        with patch.object(e,"configuration") as pin:
            with self.assertRaises((ValueError,OSError)):e.generate(DATA,p["plan_sha256"],self.config,state=str(self.root),candidate=str(dest),confirm=True)
            pin.assert_not_called()
        self.assertEqual(dest.read_bytes(),b"original")
