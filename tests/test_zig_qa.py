import os,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import zig_qa as z,code_qa,runtime_bundle
from test_skill_projects import phase

class Zig(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name)/("zig-"+os.uname().machine+"-linux-0.1.0");self.root.mkdir()
        for d in ("std","libc","libcxx"):(self.root/"lib"/d).mkdir(parents=True)
        self.exe=self.root/"zig";self.exe.write_bytes(b"fixture");self.exe.chmod(0o700)
        (self.root/"lib/std/test.zig").write_text("fixture")
        self.sha=runtime_bundle.tree_digest(self.root,profile="zig")
    def invoke(self,mode="good"):
        def runner(work,args,**kw):
            label=kw["label"]
            if label.endswith("preflight"):return phase("GLIMMER_SANDBOX_OK")
            if label=="zig-build":
                self.assertEqual(args,["/opt/zig/zig","build-exe","/work/main.zig","-O","ReleaseSafe","-fstrip","-femit-bin=/work/program"])
                self.assertTrue(kw["writable"]);self.assertEqual(kw["zig"],self.root)
                if mode=="compile-failure":return phase("invalid",returncode=1)
                if mode=="source-change":(work/"main.zig").write_text("changed")
                if mode!="missing":
                    p=work/"program";p.write_bytes(b"\x7fELFcompiled");p.chmod(0o700)
                return phase("")
            self.assertEqual(args,["/opt/benchmark-program"]);self.assertEqual(os.listdir(work),[])
            self.assertNotIn("zig",kw);self.assertNotIn("writable",kw)
            if mode=="artifact-change":kw["benchmark_program"].write_bytes(b"\x7fELFchanged")
            if mode=="bundle-change":(self.root/"lib/std/test.zig").write_text("changed")
            return phase("ZIG_RESULT 41\n" if mode=="wrong" else "ZIG_RESULT 42\n")
        with patch.object(code_qa,"check_dependencies"):
            return z.run({"source":"pub fn main() void {}","expected_output":"ZIG_RESULT 42\n"},zig=str(self.root),zig_sha=self.sha,runner=runner)
    def test_exact(self):self.assertEqual(self.invoke()["status"],"tests_pass")
    def test_wrong(self):self.assertEqual(self.invoke("wrong")["status"],"test_failure")
    def test_compile_failure(self):self.assertEqual(self.invoke("compile-failure")["status"],"compile_failure")
    def test_bad_output(self):
        for mode in ("missing","source-change","artifact-change","bundle-change"):
            with self.subTest(mode=mode),self.assertRaises((ValueError,OSError)):self.invoke(mode)
    def test_wrong_hash(self):
        self.sha="0"*64
        with self.assertRaises(ValueError):self.invoke()
    def test_profile_does_not_weaken_generic(self):
        with patch.object(runtime_bundle,"MAX_FILES",1):
            with self.assertRaises(ValueError):runtime_bundle.snapshot(self.root)
            self.assertEqual(len(runtime_bundle.snapshot(self.root,profile="zig")[2]),2)
            with self.assertRaises(ValueError):runtime_bundle.snapshot(self.root.parent,profile="zig")
        with self.assertRaises(ValueError):runtime_bundle.snapshot(self.root,profile="arbitrary")

@unittest.skipUnless(os.environ.get("GLIMMER_ZIG_LANG_REAL")=="1","Optional actual Zig distribution")
class ZigReal(unittest.TestCase):
    def test_correct_wrong_invalid(self):
        root=pathlib.Path(os.environ["GLIMMER_QA_ZIG_TOOLCHAIN"])
        kw={"zig":str(root),"zig_sha":runtime_bundle.tree_digest(root,profile="zig")}
        source='pub fn main() void { @import("std").debug.print("ZIG_RESULT {d}\\n", .{6 * 7}); }'
        for s,want in ((source,"tests_pass"),(source.replace("6 * 7","6 + 7"),"test_failure"),(source.replace("6 * 7","undefined_value"),"compile_failure")):
            r=z.run({"source":s,"expected_output":"ZIG_RESULT 42\n"},**kw)
            self.assertEqual(r["status"],want,r)
