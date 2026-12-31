import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import project_bundle as b, project_patch as p
class Bundle(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.temp.name)/"project";self.root.mkdir(mode=0o700)
        self.a=self.root/"a.py";self.a.write_text("a=1\n");self.a.chmod(0o600)
        self.c=self.root/"c.py";self.c.write_text("c=1\n");self.c.chmod(0o600)
        self.spec={"changes":[{"operation":"replace","path":"a.py","text":"a=2\n"},{"operation":"create","path":"b.py","text":"b=2\n"},{"operation":"replace","path":"c.py","text":"c=2\n"}]}
    def tearDown(self):self.temp.cleanup()
    def preview(self,spec=None):return b.preview(str(self.root),self.spec if spec is None else spec)
    def apply(self,token,spec=None):return b.apply(str(self.root),self.spec if spec is None else spec,token)
    def unchanged(self):
        self.assertEqual(self.a.read_text(),"a=1\n");self.assertFalse((self.root/"b.py").exists());self.assertEqual(self.c.read_text(),"c=1\n")
    def test_preview_apply_and_replay(self):
        r=self.preview();self.assertEqual(self.preview(),r);self.unchanged()
        self.assertFalse(r["atomic"]);self.assertEqual(len(r["files"]),3)
        v=self.apply(r["approve_sha"]);self.assertEqual(v["status"],"all_verified")
        self.assertEqual(self.a.read_text(),"a=2\n");self.assertEqual((self.root/"b.py").read_text(),"b=2\n");self.assertEqual(self.c.read_text(),"c=2\n")
        self.assertEqual((self.root/"b.py").stat().st_mode&0o777,0o600)
        with self.assertRaises(ValueError):self.apply(r["approve_sha"])
    def test_wrong_approval(self):
        with self.assertRaises(ValueError):self.apply("0"*64)
        self.unchanged()
    def test_change_order(self):
        r=self.preview()
        with self.assertRaises(ValueError):self.apply(r["approve_sha"],{"changes":self.spec["changes"][::-1]})
        self.unchanged()
    def test_change_text(self):
        r=self.preview()
        with self.assertRaises(ValueError):self.apply(r["approve_sha"],{"changes":[*self.spec["changes"][:2],dict(self.spec["changes"][2],text="c=3\n")]})
        self.unchanged()
    def test_invalid_last_target(self):
        spec={"changes":[*self.spec["changes"][:2],dict(self.spec["changes"][2],path="missing.py")]}
        with self.assertRaises((ValueError,OSError)):self.preview(spec)
        self.unchanged()
    def test_stale_last_before_apply(self):
        r=self.preview();self.c.write_text("external\n")
        with self.assertRaises(ValueError):self.apply(r["approve_sha"])
        self.assertEqual(self.a.read_text(),"a=1\n");self.assertFalse((self.root/"b.py").exists());self.assertEqual(self.c.read_text(),"external\n")
    def test_partial_conflict_after_first(self):
        r=self.preview();actual=p.apply
        def inject(root,path,*args,**kw):
            if path=="b.py":(self.root/"b.py").write_text("external\n")
            return actual(root,path,*args,**kw)
        with patch.object(p,"apply",side_effect=inject):
            result=self.apply(r["approve_sha"])
        self.assertEqual(result["status"],"partial_or_unverified");self.assertTrue(result["fresh_preview_required"])
        self.assertEqual([x["status"] for x in result["files"]],["verified_replaced","unverified_or_refused","not_attempted"])
        self.assertEqual(self.a.read_text(),"a=2\n");self.assertEqual((self.root/"b.py").read_text(),"external\n");self.assertEqual(self.c.read_text(),"c=1\n")
        with self.assertRaises((ValueError,OSError)):self.apply(r["approve_sha"])
        remaining={"changes":[self.spec["changes"][2]]}
        r2=self.preview(remaining);self.assertEqual(self.apply(r2["approve_sha"],remaining)["status"],"all_verified")
        self.assertEqual((self.root/"b.py").read_text(),"external\n")
    def test_duplicate_invalid(self):
        for changes in (self.spec["changes"]*2, [dict(self.spec["changes"][0],path="../x.py")], [dict(self.spec["changes"][1],expected_sha="0"*64)], []):
            with self.subTest(changes=len(changes)),self.assertRaises(ValueError):self.preview({"changes":changes})
        self.unchanged()
    def test_missing_approval(self):
        with self.assertRaises(ValueError):self.apply(None)
        self.unchanged()
    def test_sensitive_and_file_limit(self):
        for changes in ([dict(self.spec["changes"][0],text="x\0")], [dict(self.spec["changes"][0],path=f"a{i}.py") for i in range(9)]):
            with self.assertRaises(ValueError):self.preview({"changes":changes})
        self.unchanged()
if __name__=="__main__":unittest.main()
