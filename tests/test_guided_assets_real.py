import json,os,pathlib,tempfile,time,unittest
from glimmer_core import guided_assets as g,bob_asset
class FixedModel:
    def __init__(self,answer):self.answer=json.dumps(answer);self.deadline=time.monotonic()+120
    def ask(self,messages,effort):return self.answer
@unittest.skipUnless(os.environ.get("GLIMMER_GUIDED_ASSETS_REAL")=="1","Explicit installed asset runtimes opt-in.")
class RealGuidedAssets(unittest.TestCase):
    def test_both_runtimes(self):
        cases=[("garment","GLIMMER_MUSLIN_BINARY",{"template":"tshirt","fabric":"linen","body_size":"l","steps":40,"spacing_mm":45}),("creature","GLIMMER_FERRACOTTA_BINARY",{"starter":"pip","form":"adult_female","iris_rgb":[35,160,145]})]
        with tempfile.TemporaryDirectory() as td:
            for kind,key,expected in cases:
                p=pathlib.Path(td)/(kind+".glb")
                r,rc=g.propose(FixedModel(expected),{"objective":"Create a candidate.","oracle":expected},kind=kind,runtime=os.environ[key],bob=os.environ["GLIMMER_BOB_BINARY"],candidate=str(p),confirm_local_disclosure=True,confirm_trusted_runtime=True,confirm_create_candidate=True)
                self.assertEqual(rc,0,r)
                self.assertTrue(r["independent_parameter_criteria_passed"])
                self.assertEqual(bob_asset.read_asset(str(p))[1],r["candidate_sha256"])
                self.assertFalse(r["visual_quality_certified"])
