import os,unittest
from unittest.mock import patch
from glimmer_core import idris2_qa as i
SOURCE="module Candidate\npublic export\ndouble : Nat -> Nat\ndouble n = n+n\n"
CASES=[{"function":"double","arguments":[2],"expected":4},{"function":"double","arguments":[0],"expected":0}]
def spec(**kw):return dict({"source":SOURCE,"mode":"test","cases":CASES},**kw)
def step(out,rc=0):return {"returncode":rc,"timeout":False,"output_incomplete":False,"output":out}
class Validate(unittest.TestCase):
    def test_explicit(self):self.assertEqual(i.validate(spec()),spec())
    def test_no_holes(self):
        good="Welcome to Idris 2.  Enjoy yourself!\nMain> No holes\nMain> Bye for now!\n"
        self.assertTrue(i.clean_holes(step(good)))
        for r in (step(good,1),step(good.replace("No holes","1 hole: fake")),step(good+"extra"),step("Error: x\n"+good)):
            self.assertFalse(i.clean_holes(r))
    def test_source(self):
        for v in ("module Other","module Candidate\nimport System","module Candidate\n%default partial","module Candidate\nfoo=?hole","module Candidate\nf=believe_me ()","module Candidate\nf=assert_total f"):
            with self.assertRaises(ValueError):i.validate(spec(source=v))
    def test_cases(self):
        for v in ([],CASES+CASES,[{"function":"f;","arguments":[2],"expected":4}],[{"function":"f","arguments":[True],"expected":4}],[{"function":"f","arguments":[2],"expected":10001}]):
            with self.assertRaises(ValueError):i.validate(spec(cases=v))
    def test_no_consent(self):
        with patch.object(i,"bundle") as b:
            with self.assertRaises(ValueError):i.run(spec(),root="/tmp/fixture",expected_sha="0"*64)
            b.assert_not_called()
@unittest.skipUnless(os.environ.get("GLIMMER_IDRIS2_REAL")=="1","Explicit real isolated Idris2 test opt-in")
class Real(unittest.TestCase):
    def execute(self,s):return i.run(s,root=os.environ["GLIMMER_IDRIS2_ROOT"],expected_sha=os.environ["GLIMMER_IDRIS2_SHA"],confirm=True)
    def test_check(self):
        r=self.execute(spec(mode="check",cases=[]));self.assertEqual(r["status"],"check_pass",r)
    def test_true(self):
        r=self.execute(spec());self.assertEqual(r["status"],"tests_pass",r);self.assertEqual(r["confirmed_count"],2)
    def test_mutant(self):
        r=self.execute(spec(source=SOURCE.replace("n+n","n+1")));self.assertEqual(r["status"],"failed_or_unconfirmed",r);self.assertIn("Error:",r["steps"][-1]["output"])
    def test_non_total(self):
        r=self.execute(spec(source=SOURCE.replace("n+n","double n")));self.assertEqual(r["status"],"failed_or_unconfirmed",r);self.assertIn("not total",r["steps"][-1]["output"])
    def test_unused_declaration(self):
        r=self.execute(spec(source=SOURCE+"\nunused : Nat\n"));self.assertEqual(r["status"],"failed_or_unconfirmed",r);self.assertIn("hole",r["steps"][-1]["output"])
if __name__=="__main__":unittest.main()
