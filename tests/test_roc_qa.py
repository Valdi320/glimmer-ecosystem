import os
import unittest
from unittest.mock import patch
from glimmer_core import roc_qa as r
SOURCE="Probe := I64\ndouble = |x| x * 2\n"
EXPS=["double(3) == 6","double(0) == 0","double(-2) == -4"]
def spec(source=SOURCE,mode="test",expectations=EXPS):return {"module":"Probe","source":source,"mode":mode,"expectations":expectations}
def step(out,rc=0,truncated=False):return {"returncode":rc,"timeout":False,"output_incomplete":truncated,"output":out}
class Validation(unittest.TestCase):
    def test_explicit(self):self.assertEqual(r.validate(spec()),spec())
    def test_source_disallowed(self):
        for src in ("module [double]\n"+SOURCE,SOURCE+"expect True\n",SOURCE+"import Other\n",SOURCE.replace("Probe","Other")):
            with self.assertRaises(ValueError):r.validate(spec(src))
    def test_expected_invalid(self):
        for ex in ([],["1==1","1==1"],["1==1\nexpect True"],["True # comment"],["import A"],["x"*1001]):
            with self.assertRaises(ValueError):r.validate(spec(expectations=ex))
    def test_modes(self):
        for mode,ex in (("run",EXPS),("check",EXPS),("test",[])):
            with self.assertRaises(ValueError):r.validate(spec(mode=mode,expectations=ex))
    def test_extra_fields(self):
        with self.assertRaises(ValueError):r.validate(dict(spec(),arguments=["--watch"]))
    def test_count_check(self):
        for out in ("All (0) tests passed in 1.8 ms.","All (2) tests passed in 12.0 ms.","fake\nAll (3) tests passed in 12.0 ms."):
            self.assertEqual(r.classify(step(out),"Probe","test",3),"failed_or_unconfirmed")
        self.assertEqual(r.classify(step("All (3) tests passed in 12.0 ms."),"Probe","test",3),"tests_pass")
        self.assertEqual(r.classify(step("All (3) tests passed in 12.0 ms.",2),"Probe","test",3),"failed_or_unconfirmed")
        self.assertEqual(r.classify(step("All (3) tests passed in 12.0 ms.",truncated=True),"Probe","test",3),"failed_or_unconfirmed")
    def test_no_consent(self):
        with patch.object(r,"fingerprint") as f:
            with self.assertRaises(ValueError):r.run(spec(),binary="/tmp/roc",expected_sha="0"*64)
            f.assert_not_called()
@unittest.skipUnless(os.environ.get("GLIMMER_ROC_REAL")=="1","Explicit real Roc QA")
class Real(unittest.TestCase):
    def execute(self,x):return r.run(x,binary=os.environ["GLIMMER_ROC_BINARY"],expected_sha=os.environ["GLIMMER_ROC_SHA"],confirm=True)
    def test_check(self):
        p=self.execute(spec(mode="check",expectations=[]));self.assertEqual(p["status"],"check_pass",p)
    def test_three_expectations(self):
        p=self.execute(spec());self.assertEqual(p["status"],"tests_pass",p)
        self.assertEqual(p["expected_count"],3)
    def test_mutant(self):
        p=self.execute(spec(SOURCE.replace("x * 2","x + 1")));self.assertEqual(p["status"],"failed_or_unconfirmed",p)
    def test_bad_syntax(self):
        p=self.execute(spec("Probe := I64\ndouble = |x| x +\n",mode="check",expectations=[]))
        self.assertEqual(p["status"],"failed_or_unconfirmed",p)
    def test_runtime_hash(self):
        with self.assertRaises(ValueError):r.run(spec(),binary=os.environ["GLIMMER_ROC_BINARY"],expected_sha="0"*64,confirm=True)
if __name__=="__main__":unittest.main()
