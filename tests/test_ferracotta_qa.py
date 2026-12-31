import json,unittest
from glimmer_core import ferracotta_qa as f
def fixture():
    return {"schema":1,"ok":True,"dry_run":True,"form":"adult_male","digest":"a"*64,"attachments":[{"id":1},{"id":2}],"coat":{"iris_rgb":[40,135,210]}}
class FerracottaTest(unittest.TestCase):
    def test_default(self):self.assertEqual(f.specification({})["starter"],"pip")
    def test_invalid_spec(self):
        for x in ({"starter":"../x"},{"form":"--help"},{"iris_rgb":[1,2,256]},{"iris_rgb":[1,True,2]},{"operations":[]},{"iris_rgb":"123"}):
            with self.subTest(x=x),self.assertRaises(ValueError):f.specification(x)
    def test_receipt(self):self.assertEqual(f.receipt(json.dumps(fixture()),f.specification({}),True)["attachment_count"],2)
    def test_invalid_receipt(self):
        for k,v in (("schema",2),("ok",False),("dry_run",False),("form","baby"),("digest","?"),("coat",{}),("attachments",[{"id":1},{"id":1}]),("attachments",[{"id":True}])):
            x=fixture();x[k]=v
            with self.subTest(k=k),self.assertRaises(ValueError):f.receipt(json.dumps(x),f.specification({}),True)
    def test_malformed_glb(self):
        with self.assertRaises(ValueError):f.animation_metadata(b"invalid")
    def test_approval(self):
        with self.assertRaises(ValueError):f.generate({},ferracotta="/invalid",bob="/invalid",candidate="/invalid.glb")
