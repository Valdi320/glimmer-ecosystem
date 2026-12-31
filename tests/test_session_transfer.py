import os
import pathlib
import tempfile
import unittest
from glimmer_core import session_transfer as t,session_store
class Transfer(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.temp.name)
        self.a=session_store.Store(self.root/"source");self.b=session_store.Store(self.root/"destination")
        self.a.initialize();self.b.initialize()
        self.msg=[{"role":"user","content":"Fictional mensaje 😀\nlinea"},{"role":"assistant","content":"FARO-73"}]
        self.record=self.a.create(self.msg);self.sid=self.record["id"];self.file=str(self.root/"export.json")
        self.addCleanup(self.temp.cleanup)
    def preview(self):return t.preview_export(self.a,self.sid,self.file)
    def export(self):
        p=self.preview();return t.export_dialogue(self.a,self.sid,self.file,p["approve_sha"],confirm_private_export=True)
    def test_roundtrip_exact_and_no_duplicate(self):
        p=self.preview();self.assertFalse(pathlib.Path(self.file).exists())
        r=self.export();self.assertEqual(r["sha256"],p["sha256"]);self.assertEqual(os.stat(self.file).st_mode&0o777,0o600)
        n=t.import_dialogue(self.b,self.file,r["sha256"],confirm_private_import=True)
        self.assertNotEqual(n["new_session"],self.sid)
        self.assertEqual(self.b.get(n["new_session"])["messages"],self.msg)
        self.assertEqual(self.a.get(self.sid),self.record)
        repeat=t.import_dialogue(self.b,self.file,r["sha256"],confirm_private_import=True)
        self.assertEqual(repeat["status"],"matching_session_exists")
        self.assertEqual(len(self.b.inspect()["sessions"]),1)
    def test_no_confirmation(self):
        p=self.preview()
        with self.assertRaises(ValueError):t.export_dialogue(self.a,self.sid,self.file,p["approve_sha"])
        self.assertFalse(pathlib.Path(self.file).exists())
    def test_wrong_approval(self):
        with self.assertRaises(ValueError):t.export_dialogue(self.a,self.sid,self.file,"0"*64,confirm_private_export=True)
        self.assertFalse(pathlib.Path(self.file).exists())
    def test_source_changed_after_preview(self):
        p=self.preview();self.a.append(self.sid,[{"role":"user","content":"changed"}],2)
        with self.assertRaises(ValueError):t.export_dialogue(self.a,self.sid,self.file,p["approve_sha"],confirm_private_export=True)
        self.assertFalse(pathlib.Path(self.file).exists())
    def test_no_overwrite(self):
        p=self.preview();pathlib.Path(self.file).write_text("external")
        with self.assertRaises((ValueError,OSError)):t.export_dialogue(self.a,self.sid,self.file,p["approve_sha"],confirm_private_export=True)
        self.assertEqual(pathlib.Path(self.file).read_text(),"external")
    def test_import_wrong_digest(self):
        self.export()
        with self.assertRaises(ValueError):t.import_dialogue(self.b,self.file,"0"*64,confirm_private_import=True)
        self.assertEqual(len(self.b.inspect()["sessions"]),0)
    def test_changed_existing_import(self):
        r=self.export();n=t.import_dialogue(self.b,self.file,r["sha256"],confirm_private_import=True)
        self.b.append(n["new_session"],[{"role":"user","content":"later"}],2)
        with self.assertRaises(ValueError):t.import_dialogue(self.b,self.file,r["sha256"],confirm_private_import=True)
        self.assertEqual(len(self.b.get(n["new_session"])["messages"]),3)
    def test_no_system_metadata(self):
        import json
        self.export()
        data=json.loads(pathlib.Path(self.file).read_bytes());self.assertEqual(set(data),{"format","source_session","messages"})
        data["messages"].append({"role":"system","content":"not permitted"})
        raw=t.canonical(data);pathlib.Path(self.file).write_bytes(raw)
        with self.assertRaises(ValueError):t.import_dialogue(self.b,self.file,t.sha(raw),confirm_private_import=True)
    def test_refuse_shared_file(self):
        r=self.export();os.chmod(self.file,0o644)
        with self.assertRaises(ValueError):t.import_dialogue(self.b,self.file,r["sha256"],confirm_private_import=True)
if __name__=="__main__":unittest.main()
