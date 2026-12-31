import copy,json,unittest
from glimmer_core import muslin_qa as m
def fixture():
    x={k:1 for k in m.COUNTS};x["step_count"]=40
    x.update({k:0.1 for k in m.METRICS})
    x.update(bounds_min_m=[0,0,0],bounds_max_m=[1,1,1],self_collision=True,fabric="cotton_poplin",body_size="medium")
    return {"muslin_version":"2.1.0","simulation":x}
class MuslinTest(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(m.spec_of({})["template"],"tshirt")
    def test_reject_unsafe(self):
        for v in ({"steps":0},{"steps":True},{"steps":241},{"spacing_mm":1},{"template":"../../x"},{"fabric":"--no-self-collision"},{"body_size":"xx"},{"argv":[]}):
            with self.subTest(v=v),self.assertRaises(ValueError):m.spec_of(v)
    def test_report(self):
        self.assertEqual(m.normalize(json.dumps(fixture()),m.spec_of({}))["step_count"],40)
    def test_unsound_report(self):
        for key,val in (("step_count",39),("particle_count",0),("triangle_count",True),("max_speed_m_s",float("nan")),("stitch_gap_mean_mm",100),("self_collision",False),("fabric","denim"),("body_size","large"),("bounds_max_m",[-1,1,1]),("fabric_mass_kg",0)):
            x=fixture();x["simulation"][key]=val
            with self.subTest(key=key),self.assertRaises(ValueError):m.normalize(json.dumps(x),m.spec_of({}))
    def test_requires_approval(self):
        with self.assertRaises(ValueError):m.generate({},muslin="/invalid",bob="/invalid",candidate="/invalid.glb")
    def test_unverified_phase(self):
        for phase in ({"returncode":1,"timeout":False,"output_incomplete":False},{"returncode":0,"timeout":True,"output_incomplete":False},{"returncode":0,"timeout":False,"output_incomplete":True}):
            with self.assertRaises(ValueError):m.checked(phase)
