import os,pathlib,subprocess,tempfile,unittest
from unittest.mock import patch
from glimmer_core import project_git as g
class Parser(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(g.parse_status(""),{"entries":[],"omitted":0,"entry_count":0})
    def test_status_and_redaction(self):
        r=g.parse_status(" M a.txt\0A  src/b.rs\0 D c.txt\0?? newdir/\0?? .env\0?? api-key.txt\0?? .gitignore\0")
        self.assertEqual(r["entry_count"],7);self.assertEqual(r["omitted"],2)
        self.assertEqual([x["path"] for x in r["entries"]],["a.txt","src/b.rs","c.txt","newdir/",".gitignore"])
        self.assertTrue(r["entries"][3]["directory"])
    def test_malformed(self):
        for x in (" M a","warning\0","R  a\0b\0"," M /etc/passwd\0"," M ../a\0"," M a\0?? a\0","?? a//\0"," Z a\0"):
            with self.subTest(x=x),self.assertRaises(ValueError):g.parse_status(x)
    def test_limit(self):
        with self.assertRaises(ValueError):g.parse_status("".join(f"?? item{i}\0" for i in range(257)))
    def test_explicit_scope(self):
        with self.assertRaises(ValueError):g.inspect("/tmp/repo")
        for p in ("/","/etc","/usr/share","/tmp/../tmp/repo"):
            with self.assertRaises(ValueError):g.inspect(p,confirm=True)
    def test_bad_preflight_no_git(self):
        with tempfile.TemporaryDirectory(prefix="git-scope-") as tmp:
            p=pathlib.Path(tmp);repo=p/"repo";repo.mkdir();(repo/".git").mkdir()
            (repo/".git/HEAD").write_text("ref: refs/heads/main\n");(repo/".git/config").write_text("")
            start=os.getcwd()
            with patch.object(g.q,"check_dependencies"),patch.object(g.q,"run_isolated",return_value={"returncode":1,"timeout":False,"output_incomplete":False,"output":""}) as run:
                with self.assertRaises(ValueError):g.inspect(str(repo),confirm=True)
                self.assertEqual(run.call_count,1)
            self.assertEqual(os.getcwd(),start)
@unittest.skipUnless(os.environ.get("GLIMMER_PROJECT_GIT_REAL")=="1","Explicit sandboxed Git test")
class Real(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="git-scope-")
        self.p=pathlib.Path(self.tmp.name)/"repo";self.p.mkdir()
        self.git("init","-q");(self.p/"a.txt").write_text("old\n");(self.p/"deleted.txt").write_text("old\n")
        self.git("add","a.txt","deleted.txt");self.git("-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-qm","fixture")
    def tearDown(self):self.tmp.cleanup()
    def git(self,*args):subprocess.run(["/usr/bin/git","-C",str(self.p),*args],check=True,capture_output=True,env={**os.environ,"GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null"})
    def test_real_clean_and_changes(self):
        self.assertEqual(g.inspect(str(self.p),confirm=True)["entry_count"],0)
        (self.p/"a.txt").write_text("new\n");(self.p/"deleted.txt").unlink()
        (self.p/"staged.txt").write_text("add\n");self.git("add","staged.txt")
        (self.p/"api-key.txt").write_text("fake\n")
        before=(self.p/".git/index").read_bytes()
        r=g.inspect(str(self.p),confirm=True)
        self.assertEqual({e["path"]:e["code"] for e in r["entries"]},{"a.txt":" M","deleted.txt":" D","staged.txt":"A "})
        self.assertEqual(r["omitted"],1);self.assertEqual(before,(self.p/".git/index").read_bytes())
        self.assertTrue(r["read_only"]);self.assertFalse(r["model_disclosure"])
    def test_fsmonitor_disabled(self):
        self.git("config","core.fsmonitor","/work/evil.sh")
        (self.p/"evil.sh").write_text("#!/bin/sh\ntouch /work/forbidden-marker\n");(self.p/"evil.sh").chmod(0o700)
        g.inspect(str(self.p),confirm=True)
        self.assertFalse((self.p/"forbidden-marker").exists())
    def test_filter_refused(self):
        self.git("config","filter.bad.clean","touch /work/forbidden-marker")
        (self.p/".gitattributes").write_text("*.txt filter=bad\n")
        (self.p/"a.txt").write_text("new\n")
        with self.assertRaises(ValueError):g.inspect(str(self.p),confirm=True)
        self.assertFalse((self.p/"forbidden-marker").exists())
    def test_include_refused(self):
        self.git("config","include.path","/work/extra-config")
        (self.p/"extra-config").write_text("[core]\n\tfsmonitor = /work/evil.sh\n")
        with self.assertRaises(ValueError):g.inspect(str(self.p),confirm=True)
    def test_symlink_and_linked_worktree(self):
        link=pathlib.Path(self.tmp.name)/"link";link.symlink_to(self.p)
        with self.assertRaises(OSError):g.inspect(str(link),confirm=True)
        work=pathlib.Path(self.tmp.name)/"work"
        self.git("worktree","add","-q","--detach",str(work))
        with self.assertRaises(OSError):g.inspect(str(work),confirm=True)
