import copy, json, pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import code_benchmark as b, code_qa

DATA={"language":"c","baseline":"int main(void){return 0;}","optimized":"int main(void){return 0;}","expected_output":"ok\n"}
def result_json(times):
    return json.dumps({"schema_version":2,"metadata":{"hyperfine_version":"2.0.0"},"primary_metric":"time_wall_clock",
       "results":[{"command":"/opt/benchmark-program","measurements":[{"exit_code":0,"time_wall_clock":{"unit":"second","value":t}} for t in times]}]})
def phase(out,**kw):
    return {"output":out,"output_incomplete":False,"timeout":False,"returncode":0,"seconds":0.1}|kw
class Benchmark(unittest.TestCase):
    def run_fake(self,data=DATA,*,bad_output=False,fail_timing=False,post_bad=False,confirm=True,binary_change=False):
        calls=[]
        def runner(work,args,**kw):
            label=kw["label"];calls.append(label)
            if "preflight" in label:return phase("GLIMMER_SANDBOX_OK")
            if label.startswith("benchmark-compile-"):
                p=work/"program";p.write_bytes(b"\x7fELF"+label.encode());p.chmod(0o700)
                return phase("")
            self.assertNotIn("writable",kw)
            self.assertEqual(list(work.iterdir()),[])
            p=kw["benchmark_program"];self.assertTrue(p.is_file())
            if label.startswith("benchmark-output-"):
                return phase("bad\n" if bad_output or (post_bad and any(x.startswith("benchmark-timing") for x in calls)) else "ok\n")
            self.assertEqual(args,["/opt/adopted-binary","--style","none","--shell","none","--warmup","1","--runs","3","--export-json","/dev/stdout","/opt/benchmark-program"])
            if binary_change:p.write_bytes(b"\x7fELFchanged")
            return phase(result_json([0.02,0.021,0.019] if "baseline" in label else [0.01,0.011,0.009]),timeout=fail_timing)
        with patch.object(b.structural_search,"trusted",return_value=pathlib.Path("/usr/bin/hyperfine")),patch.object(code_qa,"check_dependencies"):
            r=b.run(data,hyperfine="/usr/bin/hyperfine",expected_sha="a"*64,confirm=confirm,runner=runner)
        return r,calls
    def test_correctness_and_order(self):
        r,calls=self.run_fake();self.assertEqual(r["status"],"measured")
        self.assertEqual(r["schedule"],list(b.SCHEDULE))
        self.assertEqual(r["comparison"]["verdict"],"optimized_faster_in_observed_samples")
        self.assertFalse(r["semantic_equivalence_certified"])
        self.assertEqual(len([c for c in calls if c.startswith("benchmark-output")]),6)
    def test_bad_output_stops_timing(self):
        r,calls=self.run_fake(bad_output=True);self.assertEqual(r["status"],"output_not_verified")
        self.assertFalse(any(c.startswith("benchmark-timing") for c in calls))
    def test_bad_post_output(self):
        r,_=self.run_fake(post_bad=True);self.assertEqual(r["status"],"post_timing_output_not_verified")
    def test_timing_timeout(self):
        r,_=self.run_fake(fail_timing=True);self.assertEqual(r["status"],"timing_unconfirmed")
    def test_mutated_binary(self):
        with self.assertRaises(ValueError):self.run_fake(binary_change=True)
    def test_reject_bad_schema(self):
        good=json.loads(result_json([0.01,0.02,0.03]))
        for mutation in ({"schema_version":3},{"primary_metric":"time_cpu"},{"results":[]},
                         {"metadata":{"hyperfine_version":"1"}}):
            with self.assertRaises(ValueError):b.observations(json.dumps(good|mutation))
        for value in (0,-1,float("inf"),True,11):
            with self.assertRaises(ValueError):b.observations(result_json([0.01,0.02,value]))
        bad=copy.deepcopy(good);bad["results"][0]["measurements"][0]["exit_code"]=1
        with self.assertRaises(ValueError):b.observations(json.dumps(bad))
    def test_noisy_result_is_inconclusive(self):
        r=b.comparison([.018,.02,.025,.02,.018,.02],[.019,.021,.022,.021,.018,.02]);self.assertEqual(r["verdict"],"inconclusive")
    def test_bad_request_or_confirmation(self):
        for data in (DATA|{"language":"python"},DATA|{"baseline":""},DATA|{"optimized":"x\0"},DATA|{"extra":"x"}):
            with self.assertRaises(ValueError):self.run_fake(data)
        with self.assertRaises(ValueError):self.run_fake(confirm=False)
