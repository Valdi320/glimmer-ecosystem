import hashlib
import json
import pathlib
import tempfile
import time
import unittest
from unittest.mock import patch
from glimmer_core import guided_bob as g,bob_build,bob_asset,languages
from test_bob_asset import triangle_glb

PROPOSAL=json.dumps({"script":"thing = box(1,2,3)","explanation":"A simple candidate."})
REQUEST={"objective":"Create a small object.","oracle":{"parts":1,"dimensions":[1,2,3],"min_z":0,"require_watertight":True}}
class Model:
    def __init__(self,*answers):self.answers=iter(answers);self.deadline=time.monotonic()+120;self.calls=0;self.messages=[]
    def ask(self,messages,effort):
        self.calls+=1;self.messages.append(messages);return next(self.answers)
class GuidedBob(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.output=self.root/"candidate.glb"
        self.reg=languages.Registry(self.root/"guides");self.reg.initialize();self.reg.enable("bob-pipe")
        self.sha=self.reg.show("bob-pipe")["sha256"]
    def builder(self,script,*,candidate,**kw):
        raw=triangle_glb();pathlib.Path(candidate).write_bytes(raw)
        return {"candidate_sha256":hashlib.sha256(raw).hexdigest(),"script_sha256":hashlib.sha256(script.encode()).hexdigest(),
                "mesh_inspection":{"parts":[{"bbox_min":[0,0,0],"bbox_max":[1,2,3],"watertight":True}]}}
    def run_model(self,m,request=REQUEST,builder=None,**kw):
        opts={"confirm_local_disclosure":True,"confirm_trusted_runtime":True,"confirm_create_candidate":True};opts.update(kw)
        with patch.object(bob_asset,"trusted_bob",return_value="/fiction/bob"):
            return g.propose(m,self.reg,self.sha,request,bob="dummy",candidate=str(self.output),builder=builder or self.builder,**opts)
    def test_correct_after_diagnostic(self):
        n=[]
        def builder(script,**kw):
            n.append(1)
            if len(n)==1:raise bob_build.EvaluationRejected("parse error")
            self.assertFalse(self.output.exists());return self.builder(script,**kw)
        m=Model(PROPOSAL,PROPOSAL);r,rc=self.run_model(m,builder=builder)
        self.assertEqual(rc,0,r);self.assertEqual(m.calls,2);self.assertEqual(r["attempts"][0]["status"],"evaluation_refused")
        self.assertIn("parse error",m.messages[1][1]["content"]);self.assertTrue(r["independent_criteria_passed"]);self.assertTrue(self.output.exists())
    def test_oracle_retry(self):
        n=[]
        def builder(script,**kw):
            n.append(1);r=self.builder(script,**kw)
            if len(n)==1:r["mesh_inspection"]["parts"][0]["bbox_max"]=[9,2,3]
            return r
        model=Model(PROPOSAL,PROPOSAL);r,rc=self.run_model(model,builder=builder)
        self.assertEqual(rc,0,r);self.assertEqual(r["attempts"][0]["failed_criteria"],["dimensions"])
        self.assertEqual(r["oracle"]["dimensions"],[1,2,3])
    def test_oracle_failure_no_candidate(self):
        d,rc=self.run_model(Model(PROPOSAL),request=REQUEST|{"oracle":{"parts":5}},attempts=1)
        self.assertEqual(rc,3);self.assertFalse(self.output.exists())
    def test_confirmation_and_oracle(self):
        for opts in ({"confirm_local_disclosure":False},{"confirm_trusted_runtime":False},{"confirm_create_candidate":False}):
            with self.assertRaises(ValueError):self.run_model(Model(),**opts)
        for oracle in ({"parts":True},{"dimensions":[1,2,-1]},{"tolerance":1},{"require_watertight":"yes"},{"unexpected":1}):
            with self.assertRaises(ValueError):self.run_model(Model(),request=REQUEST|{"oracle":oracle})
    def test_guide_revoked(self):
        def builder(script,**kw):
            r=self.builder(script,**kw);self.reg.disable("bob-pipe");return r
        with self.assertRaises(ValueError):self.run_model(Model(PROPOSAL),builder=builder)
        self.assertFalse(self.output.exists())
    def test_digest_mismatch(self):
        def builder(script,**kw):
            r=self.builder(script,**kw);r["candidate_sha256"]="0"*64;return r
        with self.assertRaises(ValueError):self.run_model(Model(PROPOSAL),builder=builder)
        self.assertFalse(self.output.exists())
    def test_no_oracle_not_certified(self):
        r,rc=self.run_model(Model(PROPOSAL),request=REQUEST|{"oracle":{}})
        self.assertEqual(rc,0,r);self.assertFalse(r["independent_criteria_passed"])
    def test_no_overwrite(self):
        self.output.write_bytes(b"old")
        with self.assertRaises((ValueError,OSError)):self.run_model(Model())
        self.assertEqual(self.output.read_bytes(),b"old")
if __name__=="__main__":unittest.main()
