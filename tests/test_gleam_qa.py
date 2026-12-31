import hashlib,os,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import gleam_qa as g,code_qa
from test_skill_projects import phase

class Gleam(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.compiler=self.root/"gleam";self.node=self.root/"node"
        for p in (self.compiler,self.node):p.write_bytes(b"fixture");p.chmod(0o700)
        self.sha=hashlib.sha256(b"fixture").hexdigest()
    def check_run(self,mode="good"):
        def runner(work,args,**kw):
            label=kw["label"]
            if label.endswith("preflight"):return phase("GLIMMER_SANDBOX_OK")
            if label=="gleam-compile":
                self.assertEqual(args,["/opt/adopted-binary","build","--target","javascript"]);self.assertTrue(kw["writable"])
                if mode=="compile-fail":return phase("error",returncode=1)
                p=work/"build/dev/javascript/glimmer_smoke";p.mkdir(parents=True)
                if mode=="symlink":(p/"glimmer_smoke.mjs").symlink_to(self.compiler)
                elif mode!="missing":(p/"glimmer_smoke.mjs").write_text("export function main(){return 42;}")
                if mode=="changed":(work/"src/glimmer_smoke.gleam").write_text("changed")
                return phase("compiled\n")
            self.assertEqual(label,"gleam-run");self.assertEqual(args,["/opt/node","--no-addons","/work/glimmer-harness.mjs"])
            self.assertNotIn("adopted",kw);self.assertNotIn("writable",kw)
            self.assertEqual(sorted(p.name for p in work.iterdir()),["glimmer-harness.mjs","glimmer_smoke.mjs"])
            return phase("GLEAM_RESULT 41\n" if mode=="wrong" else "GLEAM_RESULT 42\n")
        with patch.object(code_qa,"check_dependencies"):
            return g.run({"source":"pub fn main() { 42 }","expected_stdout":"GLEAM_RESULT 42\n"},compiler=str(self.compiler),compiler_sha=self.sha,node=str(self.node),node_sha=self.sha,runner=runner)
    def test_exact(self):self.assertEqual(self.check_run()["status"],"tests_pass")
    def test_wrong(self):self.assertEqual(self.check_run("wrong")["status"],"test_failure")
    def test_compile_failure(self):self.assertEqual(self.check_run("compile-fail")["status"],"compile_failure")
    def test_invalid_module_or_changed_source(self):
        for mode in ("symlink","missing","changed"):
            with self.subTest(mode=mode),self.assertRaises((ValueError,OSError)):self.check_run(mode)
    def test_bad_fingerprint(self):
        self.node.write_bytes(b"changed")
        with self.assertRaises(ValueError):self.check_run()

@unittest.skipUnless(os.environ.get("GLIMMER_GLEAM_REAL")=="1","Optional actual Gleam & Node")
class GleamReal(unittest.TestCase):
    def test_good_wrong_and_compile_error(self):
        c=os.environ["GLIMMER_GLEAM_COMPILER"];n=os.environ["GLIMMER_QA_NODE"]
        args={"compiler":c,"compiler_sha":hashlib.sha256(pathlib.Path(c).read_bytes()).hexdigest(),"node":n,"node_sha":hashlib.sha256(pathlib.Path(n).read_bytes()).hexdigest()}
        for source,status in (("pub fn main() { 40 + 2 }","tests_pass"),("pub fn main() { 40 - 2 }","test_failure"),("pub fn main() { invalid }","compile_failure")):
            r=g.run({"source":source,"expected_stdout":"GLEAM_RESULT 42\n"},**args)
            self.assertEqual(r["status"],status,r)
