import os,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import odin_qa as o,code_qa,runtime_bundle
from test_skill_projects import phase

class Odin(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.odin=self.root/"odin_bundle";self.clang=self.root/"clang_bundle"
        self.odin.mkdir();(self.clang/"bin").mkdir(parents=True)
        for p in (self.odin/"odin",self.clang/"bin/clang"):
            p.write_bytes(b"fixture");p.chmod(0o700)
        self.kw={"odin":str(self.odin),"odin_sha":runtime_bundle.tree_digest(self.odin),"clang":str(self.clang),"clang_sha":runtime_bundle.tree_digest(self.clang)}
    def invoke(self,mode="good"):
        def runner(work,args,**kw):
            label=kw["label"]
            if label.endswith("preflight"):return phase("GLIMMER_SANDBOX_OK")
            if label=="odin-build":
                self.assertEqual(args,["/opt/adopted-bundle/odin","build","/work/main.odin","-file","-out:/work/program"])
                self.assertTrue(kw["writable"]);self.assertEqual(kw["adopted_bundle"],self.odin);self.assertEqual(kw["clang_toolchain"],self.clang)
                if mode=="compile-failure":return phase("invalid",returncode=1)
                if mode=="source-change":(work/"main.odin").write_text("changed")
                if mode!="missing":
                    p=work/"program";p.write_bytes(b"\x7fELFcompiled");p.chmod(0o700)
                return phase("")
            self.assertEqual(args,["/opt/benchmark-program"]);self.assertEqual(os.listdir(work),[])
            self.assertNotIn("clang_toolchain",kw);self.assertNotIn("adopted_bundle",kw);self.assertNotIn("writable",kw)
            if mode=="artifact-change":kw["benchmark_program"].write_bytes(b"\x7fELFchanged")
            if mode=="bundle-change":(self.clang/"bin/clang").write_bytes(b"changed")
            return phase("ODIN_RESULT 41\n" if mode=="wrong" else "ODIN_RESULT 42\n")
        with patch.object(code_qa,"check_dependencies"):
            return o.run({"source":"package main","expected_stdout":"ODIN_RESULT 42\n"},runner=runner,**self.kw)
    def test_exact(self):self.assertEqual(self.invoke()["status"],"tests_pass")
    def test_wrong(self):self.assertEqual(self.invoke("wrong")["status"],"test_failure")
    def test_compile_failure(self):self.assertEqual(self.invoke("compile-failure")["status"],"compile_failure")
    def test_bad_output(self):
        for mode in ("missing","source-change","artifact-change","bundle-change"):
            with self.subTest(mode=mode),self.assertRaises((ValueError,OSError)):self.invoke(mode)
    def test_wrong_hash_and_home(self):
        self.kw["odin_sha"]="0"*64
        with self.assertRaises(ValueError):self.invoke()
        with self.assertRaises((ValueError,OSError)):o.trusted(str(pathlib.Path.home()),"odin","0"*64)

@unittest.skipUnless(os.environ.get("GLIMMER_ODIN_REAL")=="1","Optional actual Odin and Clang bundles")
class OdinReal(unittest.TestCase):
    def test_correct_wrong_invalid(self):
        odin=pathlib.Path(os.environ["GLIMMER_ODIN_BUNDLE"]);clang=pathlib.Path(os.environ["GLIMMER_ODIN_CLANG"])
        kw={"odin":str(odin),"odin_sha":runtime_bundle.tree_digest(odin),"clang":str(clang),"clang_sha":runtime_bundle.tree_digest(clang)}
        source='package main\nimport "core:fmt"\nmain :: proc() { fmt.println("ODIN_RESULT", 6 * 7) }\n'
        for s,want in ((source,"tests_pass"),(source.replace("6 * 7","6 + 7"),"test_failure"),(source.replace("6 * 7","undefined_value"),"compile_failure")):
            r=o.run({"source":s,"expected_stdout":"ODIN_RESULT 42\n"},**kw)
            self.assertEqual(r["status"],want,r)
