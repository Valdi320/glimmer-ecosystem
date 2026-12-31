import os,unittest
from unittest.mock import patch
from glimmer_core import quality_dispatch as d
SOURCE="fn double(x:u8)->u16 {(x as u16)*2}"
def spec():return {"source":SOURCE,"proofs":[{"parameters":[{"name":"x","type":"u8"}],"statement":"double(x)==(x as u16)+(x as u16)"}]}
def req(**kw):return dict({"tool":"kani","spec":spec(),"runtime":{"root":"/tmp/fixture/kani","expected_sha":"0"*64,"rust_toolchain":"/tmp/fixture/rust"}},**kw)
class Validate(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(d.catalog()),11);self.assertEqual({x["tool"] for x in d.catalog()},set(d.TOOLS))
        self.assertNotIn("argv",str(d.catalog()))
    def test_every_fixed_adapter(self):
        values={
          "kani":spec(),
          "verus":{"source":"","proofs":[{"parameters":[],"statement":"true","body":""}]},
          "lean4":{"source":"","mode":"prove","cases":[{"statement":"True","proof":"True.intro"}]},
          "idris2":{"source":"module Candidate\npublic export\ndouble : Nat -> Nat\ndouble x = x+x","mode":"test","cases":[{"function":"double","arguments":[1],"expected":2}]},
          "roc":{"module":"Probe","source":"Probe := I64\ndouble = |x| x * 2","mode":"test","expectations":["double(3) == 6"]},
          "proptest":{"source":"pub fn evaluate(x:i64)->i64 {x*x}","expected":"x*x","minimum":-10,"maximum":10,"seed":1},
          "criterion":{"baseline":"pub fn evaluate(x:i64)->i64 {x*2}","candidate":"pub fn evaluate(x:i64)->i64 {x+x}","cases":[{"input":3,"expected":6}],"benchmark_input":3},
          "flix":{"source":"def double(x: Int32): Int32 = x * 2","mode":"test","cases":[{"expected":"6","actual":"double(3)"}]},
          "koka":{"source":"fun main() { println(7) }","mode":"test","expected_stdout":"7\n"},
          "bend2":{"language":"bend2","source":"import Base\ndef main() -> U32:\n  (3 + 4 : U32)\n","mode":"test","expected_stdout":"7\n"},
          "lobster":{"language":"lobster","source":"print(3 + 4)","mode":"test","expected_stdout":"7\n"},
        }
        for tool,(module,required,optional,_,_) in d.TOOLS.items():
            with self.subTest(tool=tool):
                runtime={k:("0"*64 if k in d.SHA_KEYS else "/tmp/fixture/"+k) for k in required}
                q={"tool":tool,"spec":values[tool],"runtime":runtime};p=d.preview(q)
                with patch.object(module,"run",return_value={"status":"check_pass"}) as f:
                    self.assertEqual(d.run(q,p["approval"],confirm=True)["tool"],tool)
                    f.assert_called_once_with(values[tool],confirm=True,**runtime)
    def test_preview_no_execution(self):
        with patch.object(d.kani_qa,"run") as f:
            p=d.preview(req());self.assertEqual(p["status"],"review_ready");self.assertFalse(p["execution_performed"]);self.assertFalse(p["runtime_verified"]);f.assert_not_called()
    def test_extra_fields(self):
        for x in (req(tool="shell"),req(runtime=dict(req()["runtime"],argv=["x"])),req(runtime={"root":"/tmp/fixture/kani","expected_sha":"0"*64}),req(spec={"source":"", "proofs":[]}),req(runtime=dict(req()["runtime"],root="../x"))):
            with self.assertRaises(ValueError):d.preview(x)
    def test_mismatch(self):
        value={"language":"lobster","source":"print(3+4)","mode":"test","expected_stdout":"7\n"}
        with self.assertRaises(ValueError):d.preview(req(tool="bend2",spec=value,runtime={"root":"/tmp/fixture/runtime","expected_sha":"0"*64}))
    def test_approval(self):
        q=req();p=d.preview(q)
        with patch.object(d.kani_qa,"run",return_value={"status":"proofs_pass","verified_count":1}) as f:
            with self.assertRaises(ValueError):d.run(q,p["approval"])
            with self.assertRaises(ValueError):d.run(req(runtime=dict(q["runtime"],expected_sha="1"*64)),p["approval"],confirm=True)
            f.assert_not_called()
            r=d.run(q,p["approval"],confirm=True);f.assert_called_once_with(q["spec"],confirm=True,**q["runtime"])
            self.assertEqual(r["status"],"proofs_pass");self.assertFalse(r["universal_correctness_certified"])
    def test_underlying_failure_preserved(self):
        q=req();p=d.preview(q)
        with patch.object(d.kani_qa,"run",return_value={"status":"failed_or_unconfirmed"}) as f:
            self.assertEqual(d.run(q,p["approval"],confirm=True)["status"],"failed_or_unconfirmed")
@unittest.skipUnless(os.environ.get("GLIMMER_QUALITY_DISPATCH_REAL")=="1","Explicit real isolated dispatch integration")
class Real(unittest.TestCase):
    def execute(self,tool,s,runtime):
        q={"tool":tool,"spec":s,"runtime":runtime};p=d.preview(q);return d.run(q,p["approval"],confirm=True)
    def test_other_real_routes(self):
        def bound(tag):return {"root":os.environ["GLIMMER_"+tag+"_ROOT"],"expected_sha":os.environ["GLIMMER_"+tag+"_SHA"]}
        rust={"rust_toolchain":os.environ["GLIMMER_PROPTEST_RUST"],"zig_toolchain":os.environ["GLIMMER_QA_ZIG_TOOLCHAIN"]}
        rows=[
          ("idris2",{"source":"module Candidate\npublic export\ndouble : Nat -> Nat\ndouble x = x+x","mode":"test","cases":[{"function":"double","arguments":[1],"expected":2}]},bound("IDRIS2"),"tests_pass"),
          ("roc",{"module":"Probe","source":"Probe := I64\ndouble = |x| x * 2","mode":"test","expectations":["double(3) == 6"]},{"binary":os.environ["GLIMMER_ROC_BINARY"],"expected_sha":os.environ["GLIMMER_ROC_SHA"]},"tests_pass"),
          ("proptest",{"source":"pub fn evaluate(x:i64)->i64 {x*x}","expected":"x*x","minimum":-10,"maximum":10,"seed":1},bound("PROPTEST")|rust,"properties_pass"),
          ("criterion",{"baseline":"pub fn evaluate(x:i64)->i64 {x*2}","candidate":"pub fn evaluate(x:i64)->i64 {x+x}","cases":[{"input":3,"expected":6}],"benchmark_input":3},bound("CRITERION")|rust,"measured"),
          ("flix",{"source":"def double(x: Int32): Int32 = x * 2","mode":"test","cases":[{"expected":"6","actual":"double(3)"}]},bound("FLIX"),"tests_pass"),
          ("koka",{"source":"fun main()\n  println(3 + 4)\n","mode":"test","expected_stdout":"7\n"},{"koka":os.environ["GLIMMER_KOKA_ROOT"],"koka_sha":os.environ["GLIMMER_KOKA_SHA"],"linker":os.environ["GLIMMER_KOKA_LINKER"],"linker_sha":os.environ["GLIMMER_KOKA_LINKER_SHA"]},"tests_pass"),
          ("bend2",{"language":"bend2","source":"import Base\ndef main() -> U32:\n  (3 + 4 : U32)\n","mode":"test","expected_stdout":"7\n"},bound("BEND"),"tests_pass"),
          ("lobster",{"language":"lobster","source":"print(3 + 4)","mode":"test","expected_stdout":"7\n"},bound("LOBSTER"),"tests_pass"),
        ]
        for tool,s,runtime,status in rows:
            with self.subTest(tool=tool):
                r=self.execute(tool,s,runtime);self.assertEqual(r["status"],status,r)
    def test_real_kani(self):
        r=self.execute("kani",spec(),{"root":os.environ["GLIMMER_KANI_ROOT"],"expected_sha":os.environ["GLIMMER_KANI_SHA"],"rust_toolchain":os.environ["GLIMMER_KANI_RUST"]})
        self.assertEqual(r["status"],"proofs_pass",r)
    def test_real_lean(self):
        r=self.execute("lean4",{"source":"","mode":"prove","cases":[{"statement":"∀ n : Nat, n+0=n","proof":"fun _n => rfl"}]},{"root":os.environ["GLIMMER_LEAN4_ROOT"],"expected_sha":os.environ["GLIMMER_LEAN4_SHA"]})
        self.assertEqual(r["status"],"proofs_pass",r)
    def test_real_verus(self):
        r=self.execute("verus",{"source":"","proofs":[{"parameters":[{"name":"x","type":"int"}],"statement":"x+1==x","body":""}]},{"root":os.environ["GLIMMER_VERUS_ROOT"],"expected_sha":os.environ["GLIMMER_VERUS_SHA"],"rust_toolchain":os.environ["GLIMMER_VERUS_RUST"]})
        self.assertEqual(r["status"],"failed_or_unconfirmed",r)
if __name__=="__main__":unittest.main()
