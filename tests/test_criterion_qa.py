import os,unittest,tempfile,pathlib,json
from unittest.mock import patch
from glimmer_core import criterion_qa as c
def spec(**kw):return dict({"baseline":"pub fn evaluate(x:i64)->i64 {x*2}","candidate":"pub fn evaluate(x:i64)->i64 {x+x}","cases":[{"input":0,"expected":0},{"input":17,"expected":34},{"input":-2,"expected":-4}],"benchmark_input":17},**kw)
def step(out,rc=0):return {"returncode":rc,"timeout":False,"output_incomplete":False,"output":out}
class Validate(unittest.TestCase):
    def test_explicit(self):self.assertEqual(c.validate(spec()),spec())
    def test_invalid(self):
        for x in (spec(benchmark_input=3),spec(cases=[]),spec(cases=[{"input":True,"expected":1}]),spec(cases=[{"input":17,"expected":34}]*2),spec(baseline="")):
            with self.assertRaises(ValueError):c.validate(x)
    def test_receipt(self):
        out="Benchmarking baseline\nBenchmarking baseline: Collecting 10 samples in estimated 1 s\nbaseline time: [1 ns 2 ns 3 ns]\nBenchmarking candidate\nBenchmarking candidate: Collecting 10 samples in estimated 1 s\ncandidate time: [1 ns 2 ns 3 ns]\nGLIMMER_CRITERION_DONE 3"
        self.assertTrue(c.receipt(step(out),("baseline","candidate"),3))
        self.assertFalse(c.receipt(step(out),("candidate","baseline"),3))
        self.assertFalse(c.receipt(step(out.replace("10 samples","9 samples")),("baseline","candidate"),3))
    def test_intervals(self):
        with tempfile.TemporaryDirectory() as d:
            w=pathlib.Path(d);p=w/"criterion-results/baseline/new";p.mkdir(parents=True)
            data={"sampling_mode":"Flat","iters":[100]*10,"times":[200]*10}
            metric={"point_estimate":2,"confidence_interval":{"confidence_level":.95,"lower_bound":1.8,"upper_bound":2.2}}
            (p/"sample.json").write_text(json.dumps(data));(p/"estimates.json").write_text(json.dumps({"mean":metric,"median":metric}))
            self.assertEqual(c.observations(w,"baseline")["median"]["point_ns"],2)
            data["times"]=[100]*10;(p/"sample.json").write_text(json.dumps(data))
            with self.assertRaises(ValueError):c.observations(w,"baseline")
    def test_no_consent(self):
        with patch.object(c,"bundle") as b:
            with self.assertRaises(ValueError):c.run(spec(),root="/tmp/fixture",expected_sha="0"*64,rust_toolchain=None)
            b.assert_not_called()
@unittest.skipUnless(os.environ.get("GLIMMER_CRITERION_REAL")=="1","Explicit real isolated Criterion test opt-in")
class Real(unittest.TestCase):
    def execute(self,s):return c.run(s,root=os.environ["GLIMMER_CRITERION_ROOT"],expected_sha=os.environ["GLIMMER_CRITERION_SHA"],rust_toolchain=os.environ["GLIMMER_PROPTEST_RUST"],zig_toolchain=os.environ.get("GLIMMER_QA_ZIG_TOOLCHAIN"),confirm=True)
    def test_real_measure(self):
        r=self.execute(spec());self.assertEqual(r["status"],"measured",r);self.assertEqual(len(r["rounds"]),2);self.assertFalse(r["production_speedup_certified"])
    def test_bad_output(self):
        r=self.execute(spec(candidate="pub fn evaluate(x:i64)->i64 {x+1}"));self.assertEqual(r["status"],"output_not_verified",r);self.assertFalse(r["timing_performed"])
    def test_bad_type(self):
        r=self.execute(spec(candidate="pub fn evaluate(x:i64)->i64 {true}"));self.assertEqual(r["status"],"compile_failed_or_unconfirmed",r)
if __name__=="__main__":unittest.main()
