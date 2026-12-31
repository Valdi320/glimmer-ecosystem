import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import quickstart as q,session_store,project_capabilities,languages

class Quickstart(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.parent=pathlib.Path(self.temp.name)
        self.root=self.parent/"newspace";self.addCleanup(self.temp.cleanup)
    def test_init_and_inspect(self):
        r=q.initialize(str(self.root),["python","rust"])
        self.assertEqual(r,q.inspect_workspace(str(self.root)))
        self.assertEqual(r["enabled_guides"],2);self.assertEqual(r["grants"],0);self.assertEqual(r["session_count"],0)
        self.assertFalse(r["network_used"]);self.assertEqual(self.root.stat().st_mode&0o777,0o700)
    def test_existing_refused(self):
        q.initialize(str(self.root),[]);before=(self.root/"workspace.json").read_bytes()
        with self.assertRaises(ValueError):q.initialize(str(self.root),["rust"])
        self.assertEqual((self.root/"workspace.json").read_bytes(),before)
        self.assertEqual(q.inspect_workspace(str(self.root))["enabled_guides"],0)
    def test_symlink_refused(self):
        target=self.parent/"existing";target.mkdir();self.root.symlink_to(target)
        with self.assertRaises(ValueError):q.initialize(str(self.root),[])
        self.assertEqual(list(target.iterdir()),[])
    def test_invalid_guides_no_creation(self):
        with self.assertRaises(ValueError):q.initialize(str(self.root),["not-real"])
        self.assertFalse(self.root.exists());self.assertEqual(list(self.parent.iterdir()),[])
    def test_partial_stage_preserved(self):
        with patch.object(languages.Registry,"initialize",side_effect=OSError("test")):
            with self.assertRaises(q.Incomplete) as err:q.initialize(str(self.root),[])
        self.assertFalse(self.root.exists());stage=pathlib.Path(err.exception.stage)
        self.assertTrue((stage/"sessions").is_dir())
        with self.assertRaises((ValueError,OSError)):q.inspect_workspace(str(stage))
    def test_no_overwrite_concurrent(self):
        actual=q.secure_files._patch_rename_noreplace
        def inject(parent,source,destination):
            self.root.mkdir();(self.root/"marker").write_text("external")
            return actual(parent,source,destination)
        with patch.object(q.secure_files,"_patch_rename_noreplace",side_effect=inject):
            with self.assertRaises(q.Incomplete):q.initialize(str(self.root),[])
        self.assertEqual((self.root/"marker").read_text(),"external")
    def test_session_reopens(self):
        q.initialize(str(self.root),[])
        store=session_store.Store(self.root/"sessions");r=store.create([{"role":"user","content":"Fictional question"}])
        self.assertEqual(q.inspect_workspace(str(self.root))["session_count"],1)
        self.assertEqual(store.get(r["id"])["messages"][0]["content"],"Fictional question")
    def test_chat_permission_and_forward(self):
        import sys
        q.initialize(str(self.root),[])
        calls=[]
        def fake():calls.append(sys.argv[:]);return 0
        with self.assertRaises(ValueError):q.chat(str(self.root),"http://127.0.0.1:8080","local",assistant_main=fake)
        self.assertEqual(calls,[])
        before=sys.argv[:];self.assertEqual(q.chat(str(self.root),"http://127.0.0.1:8080","local",confirm_local_disclosure=True,assistant_main=fake),0)
        self.assertEqual(sys.argv,before);self.assertIn(str(self.root/"sessions"),calls[0]);self.assertIn("--interactive",calls[0])
if __name__=="__main__":unittest.main()
