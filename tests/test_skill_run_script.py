import copy,hashlib,os,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import adopted_skills as a,code_qa,runtime_bundle
from test_skill_projects import META,OP,phase
from test_skill_artifact import tok
class RunScript(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.exe=self.root/"compiler";self.exe.write_bytes(b"fixture");self.exe.chmod(0o700)
        operation=copy.deepcopy(OP)
        operation["project"]["files"]["play.txt"]="wait 120\nprint\n"
        operation["argv"]=["build",tok("artifact"),tok("input")]
        operation["artifact"]={"kind":"elf","path":"program","run_script":"play.txt"}
        self.m=META|{"runtime":{"executable":str(self.exe),"sha256":hashlib.sha256(b"fixture").hexdigest(),"operations":{"check-project":operation}}}
    def call(self,change=False):
        def runner(work,args,**kw):
            label=kw["label"]
            if label.endswith("preflight"):return phase("GLIMMER_SANDBOX_OK")
            if label=="skill-compile":
                p=work/"program";p.write_bytes(b"\x7fELFcompiled");p.chmod(0o700)
                return phase("compiled\n")
            self.assertEqual(args,["/opt/benchmark-program","--run","/work/play.txt"])
            self.assertEqual(os.listdir(work),["play.txt"])
            self.assertEqual((work/"play.txt").read_text(),"wait 120\nprint\n")
            self.assertNotIn("adopted_bundle",kw);self.assertNotIn("writable",kw)
            if change:(work/"play.txt").write_text("changed")
            return phase("correct\n")
        with patch.object(code_qa,"check_dependencies"):return a.invoke(self.m,"check-project","source",runner=runner)
    def test_exact_script_only(self):
        r=self.call();self.assertTrue(r["ok"]);self.assertEqual(r["untrusted_output"],"correct\n")
    def test_changed_script_rejected(self):
        with self.assertRaises((ValueError,OSError)):self.call(True)
    def test_arbitrary_paths_and_source_rejected(self):
        for p in ("/etc/passwd","../play.txt","src/main.blood","other.txt"):
            m=copy.deepcopy(self.m);m["runtime"]["operations"]["check-project"]["artifact"]["run_script"]=p
            with self.subTest(p=p),self.assertRaises(ValueError):a.validate(m)
