import os,unittest
from unittest.mock import patch
from glimmer_core import lean4_qa as l
SOURCE="def double (n : Nat) : Nat := n+n"
CASES=[{"function":"double","arguments":[2],"expected":4},{"function":"double","arguments":[0],"expected":0}]
def spec(**kw):return dict({"source":SOURCE,"mode":"test","cases":CASES},**kw)
def step(out,rc=0):return {"returncode":rc,"timeout":False,"output_incomplete":False,"output":out}
class Validate(unittest.TestCase):
    def test_explicit(self):self.assertEqual(l.validate(spec()),spec())
    def test_bad_source(self):
        for s in ("axiom fake : False","theorem x : False := by sorry","import Mathlib","set_option maxHeartbeats 0","macro foo : term => x","def glimmerProof01 := 1","def z := native_decide"):
            with self.assertRaises(ValueError):l.validate(spec(source=s))
    def test_cases(self):
        for cs in ([],CASES+CASES,[{"function":"f;","arguments":[2],"expected":4}],[{"function":"f","arguments":[True],"expected":4}]):
            with self.assertRaises(ValueError):l.validate(spec(cases=cs))
    def test_receipt(self):
        good="'glimmerProof01' does not depend on any axioms\n"
        self.assertEqual(l.classify(step(good),1),"proofs_pass")
        for r in (step(good,1),step("'glimmerProof01' depends on axioms: [sorryAx]"),step(good+good),step(good+"warning: x")):
            self.assertEqual(l.classify(r,1),"failed_or_unconfirmed")
    def test_no_consent(self):
        with patch.object(l,"bundle") as b:
            with self.assertRaises(ValueError):l.run(spec(),root="/tmp/fixture",expected_sha="0"*64)
            b.assert_not_called()
@unittest.skipUnless(os.environ.get("GLIMMER_LEAN4_REAL")=="1","Explicit real isolated Lean4 test opt-in")
class Real(unittest.TestCase):
    def execute(self,s):return l.run(s,root=os.environ["GLIMMER_LEAN4_ROOT"],expected_sha=os.environ["GLIMMER_LEAN4_SHA"],confirm=True)
    def test_check(self):
        r=self.execute(spec(mode="check",cases=[]));self.assertEqual(r["status"],"check_pass",r)
    def test_true(self):
        r=self.execute(spec());self.assertEqual(r["status"],"proofs_pass",r);self.assertEqual(r["confirmed_count"],2)
    def test_mutant(self):
        r=self.execute(spec(source=SOURCE.replace("n+n","n+1")));self.assertEqual(r["status"],"failed_or_unconfirmed",r)
    def test_general(self):
        r=self.execute(spec(source="",mode="prove",cases=[{"statement":"∀ n : Nat, n + 0 = n","proof":"fun _n => rfl"}]));self.assertEqual(r["status"],"proofs_pass",r)
    def test_false_general(self):
        r=self.execute(spec(source="",mode="prove",cases=[{"statement":"∀ n : Nat, n + 1 = n","proof":"fun _n => rfl"}]));self.assertEqual(r["status"],"failed_or_unconfirmed",r)
if __name__=="__main__":unittest.main()
