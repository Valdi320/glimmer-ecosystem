import hashlib,os,pathlib,subprocess,tempfile,unittest
from unittest.mock import patch
from glimmer_core import project_git_diff as d
OID="a"*40
class Pure(unittest.TestCase):
    def test_exact_head(self):self.assertEqual(d.parse_entry("100644 blob "+OID+"\ta.txt\0","a.txt","head"),("100644",OID))
    def test_exact_index(self):self.assertEqual(d.parse_entry("100755 "+OID+" 0\ta.txt\0","a.txt","index"),("100755",OID))
    def test_absence(self):self.assertIsNone(d.parse_entry("","a.txt","head"))
    def test_malformed(self):
        for out in ("100644 blob "+OID+"\tb.txt\0","120000 blob "+OID+"\ta.txt\0","100644 blob "+OID+"\ta.txt","100644 blob "+OID+"\ta.txt\0"+"x\0"):
            with self.subTest(out=out),self.assertRaises(ValueError):d.parse_entry(out,"a.txt","head")
        with self.assertRaises(ValueError):d.parse_entry("100644 "+OID+" 1\ta.txt\0","a.txt","index")
    def test_hash(self):
        raw=b"one\n";oid=hashlib.sha1(b"blob 4\0"+raw).hexdigest()
        with patch.object(d,"command",return_value="one\n"):self.assertEqual(d.git_blob(("100644",oid)),("100644",raw))
        with patch.object(d,"command",return_value="other\n"),self.assertRaises(ValueError):d.git_blob(("100644",oid))
    def test_text_safety(self):
        for text in (b"\0",b"\xff",b"abc\x1b",b"a\r",b"x"*24001):
            with self.subTest(text=text[:10]),self.assertRaises(ValueError):d.checked_text(text)
    def test_sensitive_and_long_line_refused(self):
        for raw in (b"password: synthetic-fixture-value",b"x"*4097,b"x\n"*2001):
            with self.subTest(n=len(raw)),self.assertRaises(ValueError):d.checked_text(raw)
    def test_diff_eof(self):
        r=d.compare(("100644",b"a"),("100644",b"a\n"),"HEAD","index","a.txt")
        self.assertTrue(r["different"]);self.assertIn("-a",r["diff_lines"]);self.assertIn("+a\n",r["diff_lines"])
    def test_empty_and_mode(self):
        self.assertTrue(d.compare(None,("100644",b""),"index","worktree","a.txt")["different"])
        self.assertTrue(d.compare(("100644",b""),("100755",b""),"index","worktree","a.txt")["different"])
    def test_scope_and_confirmation(self):
        with self.assertRaises(ValueError):d.inspect("/tmp/repo","a.txt")
        for path in ("..","../a.txt",".git/config","api-key.txt","image.png","vendor/thing.rs"):
            with self.subTest(path=path),self.assertRaises(ValueError):d.selected_path(path)
    def test_preflight_refusal(self):
        with tempfile.TemporaryDirectory(prefix="git-review-") as raw:
            root=pathlib.Path(raw)/"repo";root.mkdir();dot=root/".git";dot.mkdir();(dot/"HEAD").write_text("ref: refs/heads/main\n");(dot/"config").write_text("")
            with patch.object(d.g.q,"check_dependencies"),patch.object(d.g.q,"run_isolated",return_value={"returncode":1,"timeout":False,"output_incomplete":False,"output":""}) as run:
                with self.assertRaises(ValueError):d.inspect(str(root),"a.txt",confirm=True)
                self.assertEqual(run.call_count,1)
@unittest.skipUnless(os.environ.get("GLIMMER_PROJECT_GIT_REAL")=="1","Explicit real isolated Git")
class Real(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="git-review-");self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)/"repo";self.root.mkdir()
        self.git("init","-q");(self.root/"a.txt").write_text("old\n");self.git("add","a.txt");self.git("-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-qm","fixture")
    def git(self,*args):subprocess.run(["/usr/bin/git","-C",str(self.root),*args],check=True,capture_output=True,env={**os.environ,"GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null"})
    def inspect(self,path="a.txt"):return d.inspect(str(self.root),path,confirm=True)
    def test_staged_unstaged(self):
        p=self.root/"a.txt";p.write_text("staged\n");self.git("add","a.txt");p.write_text("working\n")
        before=(self.root/".git/index").read_bytes()
        r=self.inspect();self.assertIn("+staged\n",r["staged"]["diff_lines"]);self.assertIn("+working\n",r["unstaged"]["diff_lines"])
        self.assertEqual(before,(self.root/".git/index").read_bytes());self.assertEqual(p.read_text(),"working\n");self.assertFalse(r["model_disclosure"])
    def test_clean(self):
        r=self.inspect();self.assertFalse(r["staged"]["different"]);self.assertFalse(r["unstaged"]["different"])
    def test_untracked(self):
        (self.root/"new.txt").write_text("hello\n");r=self.inspect("new.txt");self.assertFalse(r["staged"]["different"]);self.assertTrue(r["unstaged"]["different"]);self.assertIn("+hello\n",r["unstaged"]["diff_lines"])
    def test_deleted(self):
        (self.root/"a.txt").unlink();r=self.inspect();self.assertTrue(r["unstaged"]["different"]);self.assertFalse(r["unstaged"]["after"]["exists"])
    def test_symlink(self):
        p=self.root/"a.txt";p.unlink();p.symlink_to("/etc/passwd")
        with self.assertRaises(OSError):self.inspect()
    def test_binary(self):
        (self.root/"a.txt").write_bytes(b"\0")
        with self.assertRaises(ValueError):self.inspect()
    def test_filter_refused(self):
        self.git("config","filter.bad.clean","touch /work/forbidden-marker");(self.root/".gitattributes").write_text("*.txt filter=bad\n")
        with self.assertRaises(ValueError):self.inspect()
        self.assertFalse((self.root/"forbidden-marker").exists())
    def test_head_sensitive_even_if_work_clean(self):
        p=self.root/"a.txt";p.write_text("password: synthetic-fixture-value\n");self.git("add","a.txt");self.git("-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-qm","fixture2");p.write_text("clean\n")
        with self.assertRaises(ValueError):self.inspect()
    def test_hardlink_refused(self):
        os.link(self.root/"a.txt",self.root/"copy.txt")
        with self.assertRaises(ValueError):self.inspect()
    def test_literal_path(self):
        (self.root/"a[1].txt").write_text("exact\n");(self.root/"a1.txt").write_text("other\n")
        self.git("add","a[1].txt","a1.txt")
        r=self.inspect("a[1].txt");self.assertIn("+exact\n",r["staged"]["diff_lines"]);self.assertNotIn("+other\n",r["staged"]["diff_lines"])
    def test_change_during_observation(self):
        original=d.snapshot;called=0
        def drift(fd,path,parts):
            nonlocal called
            r=original(fd,path,parts);called+=1
            if called==1:(self.root/"a.txt").write_text("changed\n")
            return r
        with patch.object(d,"snapshot",drift),self.assertRaises(ValueError):self.inspect()
    def test_alternate_store_refused(self):
        (self.root/".git/objects/info/alternates").write_text("/usr/share/unknown\n")
        with self.assertRaises(ValueError):self.inspect()
