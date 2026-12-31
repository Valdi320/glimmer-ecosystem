import copy, unittest
from glimmer_core import image_plan as i
DATA={"mode":"generate","subject":"An adult brown ceramic mug on a wooden table","style":"photorealistic",
      "size":512,"count":1,"seed":123,"visible_text":[],"reference_sha256":None}
class ImagePlan(unittest.TestCase):
    def test_flux_photoreal(self):
        r=i.plan(DATA);self.assertEqual(r["backend"],"flux2-klein");self.assertEqual(r["parameters"]["steps"],4)
        self.assertFalse(r["generation_performed"])
    def test_typography_exact(self):
        r=i.plan(DATA|{"visible_text":["CAFÉ AZUL","AÑO 2027"]})
        self.assertEqual(r["backend"],"z-image-turbo");self.assertEqual(r["parameters"]["steps"],8)
        self.assertEqual(r["prompt"].count("CAFÉ AZUL"),1);self.assertEqual(r["prompt"].count("AÑO 2027"),1)
        self.assertFalse(r["exact_lettering_certified"])
    def test_edit_locks_reference(self):
        r=i.plan(DATA|{"mode":"edit","reference_sha256":"a"*64,"visible_text":["HELLO"]})
        self.assertEqual(r["backend"],"flux2-klein")
        self.assertIn("Preserve all details",r["prompt"])
    def test_invalid_requests(self):
        for d in (DATA|{"size":999},DATA|{"count":5},DATA|{"seed":True},DATA|{"mode":"edit"},DATA|{"mode":"edit","count":2,"reference_sha256":"a"*64},
                  DATA|{"reference_sha256":"a"*64},DATA|{"style":"typography"},DATA|{"visible_text":["mug"]},DATA|{"visible_text":["HI","HI"]},DATA|{"visible_text":["bad\nline"]}):
            with self.subTest(d=d),self.assertRaises((ValueError,TypeError)):i.plan(d)
    def test_approval_and_count(self):
        p=i.plan(DATA)
        for approve,confirm,outputs in ((p["plan_sha256"],False,["x"]),(p["plan_sha256"],True,[]),("wrong",True,["x"])):
            with self.assertRaises(ValueError):i.verify(DATA,approve,outputs,confirm=confirm)
