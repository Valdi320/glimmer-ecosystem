import os
import unittest
from unittest.mock import patch
from glimmer_core import experimental_qa as e
BEND="import Base\n\ndef main() -> U32:\n  (3 + 4 : U32)\n"
LOBSTER="print(3 + 4)\n"
def spec(lang,source,mode="test",expected="7\n"):return {"language":lang,"source":source,"mode":mode,"expected_stdout":expected}
class Validate(unittest.TestCase):
    def test_explicit(self):
        for lang,src in (("bend2",BEND),("lobster",LOBSTER)):self.assertEqual(e.validate(spec(lang,src)),spec(lang,src))
    def test_check_oracle(self):
        with self.assertRaises(ValueError):e.validate(spec("bend2",BEND,mode="check"))
    def test_forbidden(self):
        for lang,src in (("bend2",BEND+"\nimport Other"),("bend2",BEND+"\nfoo!()"),("bend2","def main() -> IO(Unit):\n  foo"),("lobster","import gl\nprint(0)")):
            with self.assertRaises(ValueError):e.validate(spec(lang,src))
    def test_wrong_profile(self):
        with self.assertRaises(ValueError):e.validate(spec("python","print(1)"))
    def test_no_consent(self):
        with patch.object(e,"choose_bundle") as p:
            with self.assertRaises(ValueError):e.run(spec("lobster",LOBSTER),root="/tmp/fixture",expected_sha="0"*64)
            p.assert_not_called()
    def test_no_argv(self):
        with self.assertRaises(ValueError):e.validate(dict(spec("lobster",LOBSTER),argv=["--cpp"]))
    def test_output_limits(self):
        with self.assertRaises(ValueError):e.validate(spec("lobster",LOBSTER,expected="a"*8001))
@unittest.skipUnless(os.environ.get("GLIMMER_EXPERIMENTAL_REAL")=="1","Explicit real isolated QA")
class Real(unittest.TestCase):
    def run_it(self,x):
        key="GLIMMER_BEND" if x["language"]=="bend2" else "GLIMMER_LOBSTER"
        return e.run(x,root=os.environ[key+"_ROOT"],expected_sha=os.environ[key+"_SHA"],confirm=True)
    def test_bend_check(self):
        r=self.run_it(spec("bend2",BEND,mode="check",expected=None));self.assertEqual(r["status"],"check_pass",r);self.assertFalse(r["formal_proof_certified"])
    def test_lobster_check(self):
        r=self.run_it(spec("lobster",LOBSTER,mode="check",expected=None));self.assertEqual(r["status"],"check_pass",r)
    def test_correct(self):
        for lang,src in (("bend2",BEND),("lobster",LOBSTER)):
            r=self.run_it(spec(lang,src));self.assertEqual(r["status"],"tests_pass",r)
    def test_mutant(self):
        for lang,src in (("bend2",BEND),("lobster",LOBSTER)):
            r=self.run_it(spec(lang,src.replace("3 + 4","3 + 5")));self.assertEqual(r["status"],"test_failed_or_unconfirmed",r)
    def test_invalid(self):
        for lang,src in (("bend2",BEND.replace("3 + 4",'"bad"')),("lobster","print(\n")):
            r=self.run_it(spec(lang,src));self.assertEqual(r["status"],"check_failed_or_unconfirmed",r);self.assertEqual(len(r["steps"]),2)
    def test_wrong_hash(self):
        with self.assertRaises(ValueError):e.run(spec("lobster",LOBSTER),root=os.environ["GLIMMER_LOBSTER_ROOT"],expected_sha="0"*64,confirm=True)
if __name__=="__main__":unittest.main()
