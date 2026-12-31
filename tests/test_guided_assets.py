import hashlib,json,pathlib,tempfile,time,unittest
from unittest.mock import patch
from glimmer_core import guided_assets as g,muslin_qa,bob_asset
from test_bob_asset import triangle_glb
class Model:
    def __init__(self,*answers):self.answers=iter(answers);self.deadline=time.monotonic()+120;self.calls=0
    def ask(self,messages,effort):self.calls+=1;return next(self.answers)
class GuidedAssets(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.output=self.root/"candidate.glb"
    def builder(self,spec,*,candidate,**kw):
        raw=triangle_glb();pathlib.Path(candidate).write_bytes(raw);d=hashlib.sha256(raw).hexdigest()
        return {"spec":spec,"candidate_sha256":d,"mesh_inspection":{"asset_sha256":d},"simulation":{"fabric":spec["fabric"].replace("-","_"),"body_size":{"s":"small","m":"medium","l":"large"}[spec["body_size"]],"step_count":spec["steps"]}}
    def run_model(self,m,**kw):
        opts={"kind":"garment","runtime":"dummy","bob":"dummy","candidate":str(self.output),"confirm_local_disclosure":True,"confirm_trusted_runtime":True,"confirm_create_candidate":True,"generator":self.builder,"request":{"objective":"Linen shirt","oracle":{"fabric":"linen"}}};opts.update(kw)
        with patch.object(muslin_qa,"trusted",return_value="/fiction/muslin"),patch.object(bob_asset,"trusted_bob",return_value="/fiction/bob"):return g.propose(m,**opts)
    def test_correct_after_bad_parameters(self):
        m=Model('{"fabric":"denim"}','{"fabric":"linen"}');r,rc=self.run_model(m)
        self.assertEqual(rc,0);self.assertEqual(m.calls,2);self.assertEqual(r["attempts"][0]["status"],"criteria_mismatch");self.assertTrue(self.output.exists())
    def test_invalid_no_output(self):
        r,rc=self.run_model(Model('{"command":"bad"}'),attempts=1)
        self.assertEqual(rc,3);self.assertFalse(self.output.exists())
    def test_wrong_criterion_no_output(self):
        r,rc=self.run_model(Model('{"fabric":"denim"}'),attempts=1)
        self.assertEqual(rc,3);self.assertFalse(self.output.exists())
    def test_requires_criteria_and_approval(self):
        for opts in ({"confirm_local_disclosure":False},{"confirm_trusted_runtime":False},{"confirm_create_candidate":False},{"request":{"objective":"shirt","oracle":{}}},{"request":{"objective":"shirt","oracle":{"fabric":"not-a-fabric"}}}):
            with self.subTest(opts=opts),self.assertRaises(ValueError):self.run_model(Model(),**opts)
    def test_observed_mismatch_no_output(self):
        def builder(spec,**kw):
            r=self.builder(spec,**kw);r["simulation"]["fabric"]="denim";return r
        with self.assertRaises(ValueError):self.run_model(Model('{"fabric":"linen"}'),generator=builder)
        self.assertFalse(self.output.exists())
    def test_wrong_digest_no_output(self):
        def builder(spec,**kw):
            r=self.builder(spec,**kw);r["mesh_inspection"]["asset_sha256"]="0"*64;return r
        with self.assertRaises(ValueError):self.run_model(Model('{"fabric":"linen"}'),generator=builder)
        self.assertFalse(self.output.exists())
    def test_no_overwrite(self):
        self.output.write_bytes(b"old")
        with self.assertRaises((ValueError,OSError)):self.run_model(Model())
        self.assertEqual(self.output.read_bytes(),b"old")
