import hashlib,os,pathlib,unittest
from glimmer_core import code_benchmark as b
@unittest.skipUnless(os.environ.get("GLIMMER_BENCH_REAL")=="1","Optional actual Hyperfine runtime")
class RealBenchmark(unittest.TestCase):
    def test_c_equivalent_and_mismatch(self):
        tool=os.environ["GLIMMER_BENCH_BINARY"];sha=hashlib.sha256(pathlib.Path(tool).read_bytes()).hexdigest()
        req={"language":"c","baseline":'#include <stdio.h>\nint main(void){volatile unsigned long long s=0; for(unsigned long long i=0;i<10000000;i++)s+=i; printf("%llu\\n",s);}',
             "optimized":'#include <stdio.h>\nint main(void){printf("%llu\\n",10000000ULL*9999999ULL/2);}',
             "expected_output":"49999995000000\n"}
        r=b.run(req,hyperfine=tool,expected_sha=sha,zig_toolchain=os.environ.get('GLIMMER_BENCH_ZIG'),confirm=True)
        self.assertEqual(r["status"],"measured",r)
        self.assertEqual(len(r["comparison"]["baseline"]["samples_ms"]),6)
        self.assertEqual(len(r["comparison"]["optimized"]["samples_ms"]),6)
        print("BENCH_REAL",r["comparison"]["verdict"],r["comparison"]["median_ratio_baseline_over_optimized"])
        bad=b.run(req|{"optimized":'#include <stdio.h>\nint main(void){puts("wrong");}',},hyperfine=tool,expected_sha=sha,zig_toolchain=os.environ.get('GLIMMER_BENCH_ZIG'),confirm=True)
        self.assertEqual(bad["status"],"output_not_verified")
        self.assertFalse(bad["timing_performed"])
    @unittest.skipUnless(os.environ.get("GLIMMER_BENCH_RUST"),"Optional actual Rust toolchain")
    def test_rust_real(self):
        tool=os.environ["GLIMMER_BENCH_BINARY"];sha=hashlib.sha256(pathlib.Path(tool).read_bytes()).hexdigest()
        req={"language":"rust","baseline":'fn main(){let mut s=0u64;for i in 0..1000000u64 { s += std::hint::black_box(i); } println!("{}",s);}',
             "optimized":'fn main(){println!("{}",1000000u64*999999/2);}',"expected_output":"499999500000\n"}
        r=b.run(req,hyperfine=tool,expected_sha=sha,rust_toolchain=os.environ["GLIMMER_BENCH_RUST"],zig_toolchain=os.environ.get("GLIMMER_BENCH_ZIG"),confirm=True)
        self.assertEqual(r["status"],"measured",r)
        self.assertTrue(r["same_expected_output_before_after"])
        print("BENCH_RUST_REAL",r["comparison"]["verdict"],r["comparison"]["median_ratio_baseline_over_optimized"])
