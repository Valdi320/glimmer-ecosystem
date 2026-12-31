import os,tempfile,pathlib,unittest
from unittest.mock import patch
from glimmer_core import proptest_qa as p
def spec(**kw):
    return dict({"source":"pub fn evaluate(x:i64)->i64 {x*x+2}","expected":"x*x+2","minimum":-1000,"maximum":1000,"seed":42},**kw)
def step(out,rc=0):return {"returncode":rc,"timeout":False,"output_incomplete":False,"output":out}
class Validate(unittest.TestCase):
    def test_explicit(self):self.assertEqual(p.validate(spec()),spec())
    def test_oracle(self):self.assertEqual(p.oracle("max(abs(x), -3)"),"std::cmp::max((x).abs(),(-3i64))")
    def test_invalid_oracles(self):
        for x in ("candidate.evaluate(x)","x / 0","x**2","True","x; x","x[0]","1e3","1_000_001","(lambda: 1)()","max(x)","x\ny"):
            with self.subTest(x=x),self.assertRaises(ValueError):p.validate(spec(expected=x))
    def test_bounds(self):
        for x in (spec(seed=True),spec(seed=256),spec(minimum=1000),spec(maximum=1000001),spec(source=""),spec(extra=0)):
            with self.assertRaises(ValueError):p.validate(x)
    def test_count(self):
        self.assertEqual(p.classify(step("GLIMMER_PROPTEST_PASS 256\n")),"properties_pass")
        for r in (step("GLIMMER_PROPTEST_PASS 0"),step("GLIMMER_PROPTEST_PASS 256",1),step("GLIMMER_PROPTEST_PASS 256\nother"),step("GLIMMER_PROPTEST_PASS 256\nGLIMMER_PROPTEST_PASS 256")):
            self.assertEqual(p.classify(r),"failed_or_unconfirmed")
    def test_no_consent(self):
        with patch.object(p,"bundle") as b:
            with self.assertRaises(ValueError):p.run(spec(),root="/tmp/fixture",expected_sha="0"*64,rust_toolchain=None)
            b.assert_not_called()
    def test_hash_and_bundle(self):
        from glimmer_core import runtime_bundle as b
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)/"libs";root.mkdir()
            for n in p.CRATES:(root/f"lib{n}-{'a'*16}.rlib").write_bytes(b"x")
            h=b.tree_digest(root)
            self.assertEqual(p.bundle(str(root),h)[2],"libproptest-"+'a'*16+".rlib")
            with self.assertRaises(ValueError):p.bundle(str(root),"0"*64)
            (root/"unexpected.txt").write_text("extra")
            with self.assertRaises(ValueError):p.bundle(str(root),b.tree_digest(root))
@unittest.skipUnless(os.environ.get("GLIMMER_PROPTEST_REAL")=="1","Explicit real isolated Proptest test opt-in")
class Real(unittest.TestCase):
    def run_spec(self,s):return p.run(s,root=os.environ["GLIMMER_PROPTEST_ROOT"],expected_sha=os.environ["GLIMMER_PROPTEST_SHA"],rust_toolchain=os.environ["GLIMMER_PROPTEST_RUST"],zig_toolchain=os.environ.get("GLIMMER_QA_ZIG_TOOLCHAIN"),confirm=True)
    def test_pass(self):
        r=self.run_spec(spec());self.assertEqual(r["status"],"properties_pass",r);self.assertEqual(r["cases_passed"],256)
    def test_mutant(self):
        r=self.run_spec(spec(source="pub fn evaluate(x:i64)->i64 {x*x+1}"));self.assertEqual(r["status"],"failed_or_unconfirmed",r);self.assertIn("minimal failing input",r["steps"][-1]["output"]);self.assertEqual(r["cases_passed"],0)
    def test_bad_type(self):
        r=self.run_spec(spec(source="pub fn evaluate(x:i64)->i64 {true}"));self.assertEqual(r["status"],"compile_failed_or_unconfirmed",r)
    def test_another_property(self):
        r=self.run_spec(spec(source="pub fn evaluate(x:i64)->i64 {x.clamp(-4,7)}",expected="max(-4,min(x,7))",seed=99));self.assertEqual(r["status"],"properties_pass",r)
if __name__=="__main__":unittest.main()
