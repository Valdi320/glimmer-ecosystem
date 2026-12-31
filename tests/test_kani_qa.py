import os,unittest
from unittest.mock import patch
from glimmer_core import kani_qa as k
SOURCE="fn double(x:u8)->u16 {(x as u16)*2}"
PROOFS=[{"parameters":[{"name":"x","type":"u8"}],"statement":"double(x)==(x as u16)+(x as u16)"},{"parameters":[{"name":"x","type":"u8"}],"statement":"double(x)%2==0"}]
def spec(**kw):return dict({"source":SOURCE,"proofs":PROOFS},**kw)
def step(out,rc=0):return {"returncode":rc,"timeout":False,"output_incomplete":False,"output":out}
def receipt():
    return 'Checking harness glimmer_proof_01...\nRESULTS:\nCheck 1: glimmer_proof_01.assertion.1\n\t - Status: SUCCESS\n\t - Description: ""GLIMMER_PROOF_01""\n\t - Location: proof.rs:4:1\n\nSUMMARY:\n ** 0 of 1 failed\n\nVERIFICATION:- SUCCESSFUL\nVerification Time: 0.1s\n\nManual Harness Summary:\nComplete - 1 successfully verified harnesses, 0 failures, 1 total.\n'
class Validate(unittest.TestCase):
    def test_explicit(self):self.assertEqual(k.validate(spec()),spec())
    def test_invalid_source(self):
        for x in ("kani::assume(false)","#[kani::proof] fn fake() {}","unsafe { }","include!(x)","} fn cheat() {","fn GLIMMER_PROOF_01() {}"):
            with self.assertRaises(ValueError):k.validate(spec(source=x))
    def test_proof(self):
        for x in ([],PROOFS+PROOFS,[dict(PROOFS[0],statement="true { }")],[dict(PROOFS[0],statement="kani::assume(false)")],[dict(PROOFS[0],parameters=[{"name":"x","type":"String"}])]):
            with self.assertRaises(ValueError):k.validate(spec(proofs=x))
    def test_receipt(self):
        out=receipt();self.assertTrue(k.classify(step(out),1))
        for r in (step(out,1),step(out.replace("GLIMMER_PROOF_01","different")),step(out.replace("SUCCESS","UNREACHABLE")),step(out.replace("0 of 1","0 of 0")),step(out+out)):
            self.assertFalse(k.classify(r,1))
    def test_no_consent(self):
        with patch.object(k,"bundle") as b:
            with self.assertRaises(ValueError):k.run(spec(),root="/tmp/fixture",expected_sha="0"*64,rust_toolchain=None)
            b.assert_not_called()
@unittest.skipUnless(os.environ.get("GLIMMER_KANI_REAL")=="1","Explicit real isolated Kani test opt-in")
class Real(unittest.TestCase):
    def execute(self,s):return k.run(s,root=os.environ["GLIMMER_KANI_ROOT"],expected_sha=os.environ["GLIMMER_KANI_SHA"],rust_toolchain=os.environ["GLIMMER_KANI_RUST"],confirm=True)
    def test_true(self):
        r=self.execute(spec());self.assertEqual(r["status"],"proofs_pass",r);self.assertEqual(r["verified_count"],2)
    def test_mutant(self):
        r=self.execute(spec(source=SOURCE.replace("*2","+1")));self.assertEqual(r["status"],"failed_or_unconfirmed",r);self.assertIn("VERIFICATION:- FAILED",r["steps"][-1]["output"])
    def test_overflow(self):
        r=self.execute(spec(source="fn double(x:u8)->u8 {x*2}",proofs=[dict(PROOFS[0],statement="double(x)==x.wrapping_mul(2)")]));self.assertEqual(r["status"],"failed_or_unconfirmed",r);self.assertIn("attempt to multiply with overflow",r["steps"][-1]["output"])
    def test_unwind(self):
        r=self.execute(spec(source="fn double(x:u8)->u16 { let mut n=0u16; for _ in 0..20 { n+=x as u16; } n }",proofs=[dict(PROOFS[0],statement="double(x)==(x as u16)*20")]));self.assertEqual(r["status"],"failed_or_unconfirmed",r);self.assertIn("unwinding assertion",r["steps"][-1]["output"])
if __name__=="__main__":unittest.main()
