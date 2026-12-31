import json,time,unittest
from glimmer_core import guided_image as g

REQ={"objective":"Generate a quick illustration of a red mug reading HELLO","seed":123,"reference_sha256":None,"locked":{}}
PROPOSAL={"status":"proposal","mode":"generate","subject":"red mug","style":"illustration","size":512,"count":1,"visible_text":["HELLO"]}
class Model:
    def __init__(self,*answers):
        self.answers=list(answers);self.calls=[];self.deadline=time.monotonic()+30
    def ask(self,messages,effort="high"):
        self.calls.append(messages);return self.answers.pop(0)
class GuidedImage(unittest.TestCase):
    def call(self,*answers,request=REQ,confirm=True,attempts=2):
        m=Model(*(json.dumps(a) for a in answers))
        r=g.propose(m,request,confirm_local_disclosure=confirm,attempts=attempts)
        return m,r
    def test_exact_plan_no_execution(self):
        m,r=self.call(PROPOSAL)
        self.assertEqual(r["status"],"review_required")
        self.assertEqual(r["plan"]["request"]["seed"],123)
        self.assertEqual(r["plan"]["backend"],"z-image-turbo")
        self.assertFalse(r["generation_performed"])
        self.assertFalse(r["semantic_intent_certified"])
    def test_locked_field_mismatch_retry(self):
        req=REQ|{"locked":{"size":512,"count":1,"visible_text":["HELLO"]}}
        m,r=self.call(PROPOSAL|{"size":1024},PROPOSAL,request=req)
        self.assertEqual(r["attempts"],2);self.assertEqual(r["plan"]["request"]["size"],512)
    def test_literal_not_in_objective(self):
        _,r=self.call(PROPOSAL|{"visible_text":["HOLA"]},PROPOSAL|{"visible_text":["Hi"]})
        self.assertEqual(r["status"],"incomplete")
    def test_no_reference_requires_clarification(self):
        a=PROPOSAL|{"mode":"edit","visible_text":[]}
        _,r=self.call(a,{"status":"clarify","question":"Which reference image?"})
        self.assertEqual(r["status"],"clarification_required")
    def test_reference_digest_not_disclosed(self):
        req=REQ|{"reference_sha256":"a"*64,"locked":{"mode":"edit"}}
        m,r=self.call(PROPOSAL|{"mode":"edit","visible_text":[]},request=req)
        self.assertNotIn("a"*64,m.calls[0][1]["content"]);self.assertEqual(r["plan"]["request"]["reference_sha256"],"a"*64)
        self.assertFalse(r["reference_bytes_disclosed"])
    def test_unexpected_fields_refuse(self):
        _,r=self.call(PROPOSAL|{"path":"/tmp/evil"},PROPOSAL|{"count":True})
        self.assertEqual(r["status"],"incomplete")
    def test_invalid_request_no_model_call(self):
        m=Model(json.dumps(PROPOSAL))
        for req,confirm in ((REQ,False),(REQ|{"seed":True},True),(REQ|{"locked":{"count":5}},True),(REQ|{"reference_sha256":"bad"},True)):
            with self.assertRaises((ValueError,TypeError)):
                g.propose(m,req,confirm_local_disclosure=confirm)
        self.assertEqual(m.calls,[])
    def test_locked_text_does_not_conflict_with_dummy(self):
        req=REQ|{"locked":{"visible_text":["visual"]}}
        _,r=self.call(PROPOSAL|{"visible_text":["visual"]},request=req)
        self.assertEqual(r["status"],"review_required")
