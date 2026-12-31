import os,unittest,json
from unittest.mock import patch
from glimmer_core import verus_qa as v
SOURCE="spec fn twice(x:int) -> int { x+x }"
PROOFS=[{"parameters":[{"name":"x","type":"int"}],"statement":"twice(x)==2*x","body":""},{"parameters":[{"name":"x","type":"nat"}],"statement":"x+1>x","body":""}]
def spec(**kw):return dict({"source":SOURCE,"proofs":PROOFS},**kw)
def step(out,rc=0):return {"returncode":rc,"timeout":False,"output_incomplete":False,"output":out}
def receipt(count=2,verified=2):
    return {"verus":{"version":v.VERSION,"commit":v.COMMIT,"profile":"release","platform":{"os":"linux","arch":"x86_64"}},"verification-results":{"success":True,"encountered-error":False,"encountered-vir-error":False,"is-verifying-entire-crate":True,"verified":verified,"errors":0},"func-details":{f"proof::glimmer_proof_{i:02}":{"failed_proof_notes":[]} for i in range(1,count+1)}}
class Validate(unittest.TestCase):
    def test_explicit(self):self.assertEqual(v.validate(spec()),spec())
    def test_invalid_source(self):
        for x in ("assume(false)","#[verifier::external_body]","axiom fn fake() {}","verus! {}","} proof fn cheat() {","proof fn x() requires false {}"):
            with self.assertRaises(ValueError):v.validate(spec(source=x))
    def test_proof(self):
        for x in ([],PROOFS+PROOFS,[dict(PROOFS[0],statement="true { }")],[dict(PROOFS[0],body="assume(false);")],[dict(PROOFS[0],parameters=[{"name":"x","type":"u64"}])]):
            with self.assertRaises(ValueError):v.validate(spec(proofs=x))
    def test_count(self):
        self.assertEqual(v.classify(step(json.dumps(receipt())),2),2)
        for x in (receipt(0,0),receipt(1,2),receipt(2,1)):
            self.assertEqual(v.classify(step(json.dumps(x)),2),0)
        x=receipt();x["verification-results"]["is-verifying-entire-crate"]=False
        self.assertEqual(v.classify(step(json.dumps(x)),2),0)
    def test_no_consent(self):
        with patch.object(v,"bundle") as b:
            with self.assertRaises(ValueError):v.run(spec(),root="/tmp/fixture",expected_sha="0"*64,rust_toolchain=None)
            b.assert_not_called()
@unittest.skipUnless(os.environ.get("GLIMMER_VERUS_REAL")=="1","Explicit real isolated Verus test opt-in")
class Real(unittest.TestCase):
    def execute(self,s):return v.run(s,root=os.environ["GLIMMER_VERUS_ROOT"],expected_sha=os.environ["GLIMMER_VERUS_SHA"],rust_toolchain=os.environ["GLIMMER_VERUS_RUST"],confirm=True)
    def test_true(self):
        r=self.execute(spec());self.assertEqual(r["status"],"proofs_pass",r);self.assertEqual(r["verified_count"],2)
    def test_mutant(self):
        r=self.execute(spec(source=SOURCE.replace("x+x","x+1")));self.assertEqual(r["status"],"failed_or_unconfirmed",r);self.assertIn("postcondition not satisfied",r["steps"][-1]["output"])
    def test_false(self):
        r=self.execute(spec(source="",proofs=[{"parameters":[{"name":"x","type":"int"}],"statement":"x+1==x","body":""}]));self.assertEqual(r["status"],"failed_or_unconfirmed",r)
    def test_assumption(self):
        with self.assertRaises(ValueError):self.execute(spec(proofs=[dict(PROOFS[0],body="assume(false);")]))
if __name__=="__main__":unittest.main()
