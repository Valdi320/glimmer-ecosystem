import concurrent.futures
import json
import os
import pathlib
import tempfile
import threading
import unittest
from unittest.mock import patch
from glimmer_core import project_capabilities as c

class Capabilities(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.base=pathlib.Path(self.temp.name)
        self.root=self.base/"project";self.root.mkdir()
        self.scope=self.root/"source";self.scope.mkdir()
        self.registry=c.Registry(self.base/"registry");self.registry.initialize()
        (self.scope/"main.rs").write_text("fictional line\nFictional match\n")
        (self.root/"outside.txt").write_text("outside fictional")
    def tearDown(self):self.temp.cleanup()
    def grant(self,ops=None):
        return self.registry.grant("demo",str(self.root),"source",ops or sorted(c.OPS))
    def call(self,op,args):return self.registry.invoke("demo",op,args)["result"]
    def test_empty_denial(self):
        self.assertEqual(self.registry.status()["grants"],[])
        with self.assertRaises(ValueError):self.call("project_list",{})
    def test_scope_and_read(self):
        self.grant()
        self.assertEqual(self.call("project_list",{})["paths"],["main.rs"])
        row=self.call("project_read",{"path":"main.rs","start":15,"length":9})
        self.assertEqual(row["text"],"Fictional")
        self.assertEqual(len(row["sha256"]),64)
        self.assertTrue(row["next"])
        for path in ("../outside.txt",str(self.root/"outside.txt"),"source/../outside.txt","//main.rs","./main.rs"):
            with self.assertRaises(ValueError):self.call("project_read",{"path":path})
    def test_search_exact_literal_and_receipts(self):
        self.grant()
        (self.scope/"nested").mkdir()
        (self.scope/"nested"/"data.txt").write_text("literal .* fictional")
        reply=self.registry.invoke("demo","project_search",{"query":"fictional"})
        row=reply["result"]
        self.assertEqual(row["matches_in_readable_files"],3)
        self.assertEqual(len(reply["receipt_sha256"]),64)
        self.assertEqual(len(self.call("project_search",{"query":".*"})["hits"]),1)
        self.assertEqual(self.call("project_search",{"query":"outside"})["hits"],[])
        self.assertEqual(self.call("project_search",{"query":"fictional","limit":1})["matches_in_readable_files"],3)
    def test_grant_revoke_and_no_implicit_expansion(self):
        self.grant(["project_list"])
        self.assertEqual([x["function"]["name"] for x in self.registry.schemas("demo")],["project_list"])
        with self.assertRaises(ValueError):self.call("project_read",{"path":"main.rs"})
        with self.assertRaises(ValueError):self.grant()
        self.registry.revoke("demo")
        with self.assertRaises(ValueError):self.call("project_list",{})
    def test_unknown_operations_and_schema(self):
        self.grant()
        for op,args in (("shell",{}),("project_read",{"path":"main.rs","command":"ls"}),
                        ("project_read",{"path":"main.rs","length":True}),
                        ("project_read",{"path":"main.rs","length":4001}),
                        ("project_search",{"query":"fiction","limit":0}),
                        ("project_list",{"path":"main.rs"})):
            with self.assertRaises(ValueError):self.call(op,args)
    def test_symlinks_hardlinks_and_nontext(self):
        self.grant()
        (self.scope/"link.txt").symlink_to(self.root/"outside.txt")
        (self.scope/"linkdir").symlink_to(self.root,target_is_directory=True)
        os.link(self.root/"outside.txt",self.scope/"hard.txt")
        (self.scope/"binary.txt").write_bytes(b"\0binary")
        (self.scope/"image.png").write_bytes(b"fake")
        paths=self.call("project_list",{})["paths"]
        self.assertNotIn("link.txt",paths);self.assertNotIn("hard.txt",paths)
        for path in ("link.txt","linkdir/outside.txt","hard.txt","binary.txt","image.png"):
            with self.assertRaises((ValueError,OSError)):self.call("project_read",{"path":path})
    def test_secret_filter_is_whole_file(self):
        self.grant()
        (self.scope/"credentials.json").write_text("fiction")
        (self.scope/".env").write_text("fiction")
        (self.scope/"ordinary.txt").write_text("benign line\n"+"password"+"=FAKE12345")
        self.assertNotIn("credentials.json",self.call("project_list",{})["paths"])
        with self.assertRaises(ValueError):self.call("project_read",{"path":"ordinary.txt","length":1})
        r=self.call("project_search",{"query":"benign"})
        self.assertEqual(r["hits"],[]);self.assertEqual(r["unreadable_files"],1)
        with self.assertRaises(ValueError):self.call("project_search",{"query":"password"+"=FAKE12345"})
    def test_scope_replaced(self):
        self.grant()
        self.scope.rename(self.root/"former")
        self.scope.mkdir()
        (self.scope/"new.txt").write_text("fiction")
        with self.assertRaises(ValueError):self.call("project_list",{})
    def test_root_replaced(self):
        self.grant()
        self.root.rename(self.base/"former")
        self.root.mkdir();(self.root/"source").mkdir()
        with self.assertRaises(ValueError):self.call("project_list",{})
    def test_system_and_broad_roots_denied(self):
        for root in ("/","/etc","/proc",str(pathlib.Path.home())):
            with self.assertRaises(ValueError):c.root_path(root)
    def test_grant_refuses_symlink_scope(self):
        (self.root/"other").symlink_to(self.scope,target_is_directory=True)
        with self.assertRaises(OSError):
            self.registry.grant("bad",str(self.root),"other",["project_list"])
    def test_bounded_scan(self):
        self.grant()
        (self.scope/"another.txt").write_text("fiction")
        with patch.object(c,"MAX_FILES",1):
            with self.assertRaises(ValueError):self.call("project_list",{})
        with patch.object(c,"MAX_ENTRIES",1):
            with self.assertRaises(ValueError):self.call("project_list",{})
        with patch.object(c,"MAX_BYTES",1):
            r=self.call("project_search",{"query":"fiction"})
            self.assertFalse(r["all_candidates_read"])
            self.assertLessEqual(r["bytes_read"],1)
    def test_corrupted_manifest_denied(self):
        self.grant()
        target=self.registry.base.path/c.FILE
        target.write_text('{"format":1,"format":1}')
        with self.assertRaises(ValueError):self.call("project_list",{})
        self.assertEqual(target.read_text(),'{"format":1,"format":1}')
    def test_concurrent_grants(self):
        def worker(n):
            try:
                self.grant(["project_list"])
                return True
            except ValueError:return False
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(worker,range(4))),1)
    def test_revoke_serializes_with_invocation(self):
        self.grant()
        entered=threading.Event();release=threading.Event();revoked=threading.Event()
        real=c.execute
        def block(*args):
            entered.set()
            if not release.wait(5):raise RuntimeError("test timed out")
            return real(*args)
        with patch.object(c,"execute",side_effect=block),concurrent.futures.ThreadPoolExecutor(2) as pool:
            read=pool.submit(self.call,"project_list",{})
            self.assertTrue(entered.wait(5))
            def revoke():
                self.registry.revoke("demo");revoked.set()
            future=pool.submit(revoke)
            self.assertFalse(revoked.wait(0.05))
            release.set()
            self.assertEqual(read.result(timeout=5)["paths"],["main.rs"])
            future.result(timeout=5)
        with self.assertRaises(ValueError):self.call("project_list",{})
    def test_no_project_write(self):
        before=(self.scope/"main.rs").read_bytes()
        self.grant()
        self.call("project_read",{"path":"main.rs"});self.call("project_search",{"query":"fiction"})
        self.assertEqual((self.scope/"main.rs").read_bytes(),before)
        self.assertEqual(list(self.scope.iterdir()),[self.scope/"main.rs"])

if __name__=="__main__":unittest.main()
