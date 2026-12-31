import copy,hashlib,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import adopted_skills as a,code_qa,runtime_bundle
from test_skill_projects import META,OP,phase

def tok(kind,path=None,prefix="",suffix=""):return {"kind":kind,"path":path,"prefix":prefix,"suffix":suffix}
class SkillArtifact(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.bundle=self.root/"bundle";self.bundle.mkdir()
        self.exe=self.bundle/"compiler";self.exe.write_bytes(b"synthetic executable");self.exe.chmod(0o700)
        (self.bundle/"library.rt").write_bytes(b"library")
        self.sha=hashlib.sha256(self.exe.read_bytes()).hexdigest()
        self.operation=copy.deepcopy(OP)|{"argv":["build","-o",tok("artifact"),tok("bundle","library.rt","core="),tok("input",prefix="example=",suffix=",core")],"artifact":{"kind":"elf","path":"program"}}
        self.m=META|{"runtime":{"executable":str(self.exe),"sha256":self.sha,"bundle":{"root":str(self.bundle),"entry":"compiler","tree_sha256":runtime_bundle.tree_digest(self.bundle)},"operations":{"check-project":self.operation}}}
    def call(self,mode="good"):
        calls=[]
        def runner(work,args,**kw):
            label=kw["label"];calls.append(label)
            if label.endswith("preflight"):return phase("GLIMMER_SANDBOX_OK")
            if label=="skill-compile":
                self.assertTrue(kw["writable"]);self.assertEqual(kw["adopted_bundle"],self.bundle)
                self.assertEqual(args,["/opt/adopted-bundle/compiler","build","-o","/work/program","core=/opt/adopted-bundle/library.rt","example=/work/src/main.blood,core"])
                if mode=="compile-failure":return phase("compile error",returncode=1)
                if mode=="source-change":(work/"src/main.blood").write_text("different")
                if mode!="missing":
                    p=work/"program";p.write_bytes(b"\x7fELFcompiled" if mode!="script" else b"#!/bin/sh\n");p.chmod(0o700)
                return phase("compiler diagnostic\n")
            self.assertEqual(label,"skill-elf-run")
            self.assertEqual(args,["/opt/benchmark-program"])
            self.assertNotIn("adopted_bundle",kw);self.assertNotIn("writable",kw)
            self.assertEqual(os.listdir(work),[])
            if mode=="artifact-change":kw["benchmark_program"].write_bytes(b"\x7fELFchanged")
            return phase("ok\n")
        import os
        with patch.object(code_qa,"check_dependencies"):
            r=a.invoke(self.m,"check-project","source",runner=runner)
        return r,calls
    def test_isolated_artifact_exact(self):
        r,calls=self.call();self.assertTrue(r["ok"]);self.assertEqual(r["untrusted_output"],"ok\n")
        self.assertEqual(r["compile_diagnostic"],"compiler diagnostic\n")
        self.assertFalse(r["formal_correctness_certified"])
    def test_bad_compile_no_run(self):
        r,calls=self.call("compile-failure");self.assertFalse(r["ok"]);self.assertNotIn("skill-elf-run",calls)
    def test_reject_bad_outputs(self):
        for mode in ("source-change","missing","script","artifact-change"):
            with self.subTest(mode=mode),self.assertRaises((ValueError,OSError)):self.call(mode)
    def test_invalid_args_and_collision(self):
        for artifact,argv in (({"kind":"shell","path":"program"},self.operation["argv"]),({"kind":"elf","path":"src/main.blood"},self.operation["argv"]),
                              (self.operation["artifact"],[tok("bundle","../private")]),(self.operation["artifact"],[tok("input",prefix="/home/")])):
            m=copy.deepcopy(self.m);o=m["runtime"]["operations"]["check-project"];o["artifact"]=artifact;o["argv"]=argv
            with self.assertRaises((ValueError,OSError)):a.validate(m)
    def test_bundle_cache_detects_changed_content(self):
        digest=self.m["runtime"]["bundle"]["tree_sha256"];runtime_bundle.verified(self.bundle,digest)
        (self.bundle/"library.rt").write_bytes(b"changed")
        with self.assertRaises(ValueError):runtime_bundle.verified(self.bundle,digest)
    def test_bundle_rejects_symlink(self):
        (self.bundle/"symlink").symlink_to(self.exe)
        with self.assertRaises(ValueError):runtime_bundle.snapshot(self.bundle)
