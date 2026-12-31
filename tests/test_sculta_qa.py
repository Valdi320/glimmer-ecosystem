import hashlib
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import sculta_qa as s,code_qa,guided_bob,bob_asset
from test_bob_asset import receipt
import test_guided_bob as fixtures
from test_guided_bob import Model,PROPOSAL,REQUEST

ORACLE={"required_contacts":[{"a":"a","b":"b","kind":"FlushContact"}],"forbid_intersections":True}
def record(kind,clean=True):
    return {"boolean_approximate":False,"clean":clean,"contacts":[{"a":"a","b":"b","kind":kind,"min_distance":0 if kind!="Disjoint" else .01}],"findings":[],"warnings":[]}
class Sculta(unittest.TestCase):
    def critique(self,kind="FlushContact",*,consent=True,oracle=ORACLE):
        def runner(work,args,**kw):
            label=kw["label"];return receipt("GLIMMER_SANDBOX_OK" if label=="sculta-preflight" else "sculta 0.6.0" if label=="sculta-version" else json.dumps(record(kind)))
        with patch.object(s,"trusted_sculta",return_value="/fiction/sculta"),patch.object(code_qa,"check_dependencies"):
            return s.critique("a=box(1)\nb=box(1)",sculta="dummy",confirm_trusted_runtime=consent,oracle=oracle,runner=runner)
    def test_contact_oracle(self):
        r,rc=self.critique();self.assertEqual(rc,0);self.assertTrue(r["independent_criteria_passed"])
        for kind in ("Disjoint","Intersecting"):
            r,rc=self.critique(kind);self.assertEqual(rc,3);self.assertFalse(r["independent_criteria_passed"])
            self.assertTrue(r["observations"]["clean"])
    def test_no_oracle(self):
        r,rc=self.critique(oracle={});self.assertEqual(rc,0);self.assertFalse(r["independent_criteria_passed"])
    def test_invalid_oracle(self):
        for value in ({"required_contacts":[{"a":"a","b":"a","kind":"FlushContact"}]},
                      {"forbid_intersections":1},{"required_contacts":[{"a":"a","b":"b","kind":"FlushContact"}]*2}):
            with self.assertRaises(ValueError):s.oracle_of(value)
        with self.assertRaises(ValueError):self.critique(consent=False)
    def test_approximate(self):
        r=s.normalized(json.dumps(record("FlushContact")|{"boolean_approximate":True}))
        self.assertIn("boolean_approximate",s.judge(r,s.oracle_of(ORACLE))[1])
    def test_bad_record(self):
        for change in ({"min_distance":-1},{"kind":"bad kind"},{"a":"b"}):
            v=record("FlushContact");v["contacts"][0].update(change)
            with self.assertRaises(ValueError):s.normalized(json.dumps(v))
    def test_mount(self):
        cmd=code_qa.isolated_command(pathlib.Path("/tmp/fiction"),"fixture.scope",["/opt/sculta"],sculta="/fiction/sculta")
        i=cmd.index("/opt/sculta");self.assertEqual(cmd[i-2:i+1],["--ro-bind","/fiction/sculta","/opt/sculta"])
        self.assertIn("--unshare-all",cmd)

class GuidedContacts(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.GuidedBob();self.fixture.setUp();self.addCleanup(self.fixture.temp.cleanup)
    def test_repair_before_build(self):
        f=self.fixture;counter=[];built=[]
        def critic(script,**kw):
            counter.append(1)
            rec={"source_sha256":hashlib.sha256(script.encode()).hexdigest(),"failed_criteria":[{"contact":"missing"}] if len(counter)==1 else [],
                 "observations":{"contacts":[]},"independent_criteria_passed":len(counter)>1}
            return rec,3 if len(counter)==1 else 0
        def builder(script,**kw):built.append(1);return f.builder(script,**kw)
        model=Model(PROPOSAL,PROPOSAL)
        with patch.object(s,"trusted_sculta",return_value="/fiction/sculta"):
            r,rc=f.run_model(model,request=REQUEST|{"contact_oracle":ORACLE},sculta="dummy",critic=critic,builder=builder)
        self.assertEqual(rc,0,r);self.assertEqual(len(counter),2);self.assertEqual(len(built),1)
        self.assertEqual(r["attempts"][0]["status"],"contact_criteria_failed")
        self.assertTrue(r["sculta_critique"]["independent_criteria_passed"])
    def test_contact_criteria_requires_tool(self):
        with self.assertRaises(ValueError):self.fixture.run_model(Model(),request=REQUEST|{"contact_oracle":ORACLE})
if __name__=="__main__":unittest.main()
