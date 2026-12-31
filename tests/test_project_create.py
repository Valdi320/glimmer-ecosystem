import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from glimmer_core import project_patch as pp, secure_files

class ProjectCreate(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.temp.name) / "project"
        self.root.mkdir()
        (self.root/"src").mkdir()
        self.target = self.root/"src"/"demo.py"
        self.sibling = self.root/"src"/"sibling.py"
        self.sibling.write_bytes(b"untouched\n")
        self.content = b"def value():\n    return 17\n"
    def tearDown(self):
        self.temp.cleanup()
    def preview(self, content=None, **kw):
        return pp.preview(str(self.root), "src/demo.py", self.content if content is None else content, create=True, **kw)
    def apply(self, token, content=None, **kw):
        return pp.apply(str(self.root), "src/demo.py", self.content if content is None else content, token, create=True, **kw)
    def assert_clean(self):
        self.assertFalse(list(self.target.parent.glob(".glimmer-create-*")))
    def test_create_real_exact_private(self):
        p = self.preview()
        self.assertFalse(self.target.exists())
        self.assertIsNone(p["before_sha256"])
        self.assertEqual(p["after_sha256"], pp.sha(self.content))
        self.assertIn("+    return 17\n", p["diff_lines"])
        self.assertEqual(p, self.preview())
        r = self.apply(p["approve_sha"])
        self.assertEqual(r["status"], "verified_created")
        self.assertEqual(self.target.read_bytes(), self.content)
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.target.stat().st_uid, os.getuid())
        self.assertEqual(self.target.stat().st_gid, p["gid"])
        self.assertEqual(self.sibling.read_bytes(), b"untouched\n")
        self.assert_clean()
    def test_approval_and_operation_binding(self):
        p = self.preview()
        for token, content in (("bad", self.content), ("0"*64, self.content), (p["approve_sha"], b"another\n")):
            with self.assertRaises(ValueError):
                self.apply(token, content)
        self.assertFalse(self.target.exists())
        with self.assertRaises(ValueError):
            pp.apply(str(self.root), "src/other.py", self.content, p["approve_sha"], create=True)
        for kwargs in ({"rollback": True}, {"expected_sha": "0"*64}, {"unknown": True}):
            with self.assertRaises(ValueError):
                self.preview(**kwargs)
        with self.assertRaises(FileNotFoundError):
            pp.apply(str(self.root), "src/demo.py", self.content, p["approve_sha"])
    def test_existing_and_lost_ack_never_overwrite(self):
        p = self.preview()
        self.apply(p["approve_sha"])
        st = self.target.stat()
        # Simulate ACK loss by discarding receipt; retry must not pretend success.
        with self.assertRaises(FileExistsError):
            self.apply(p["approve_sha"])
        with self.assertRaises(FileExistsError):
            self.preview()
        self.assertEqual(self.target.stat().st_ino, st.st_ino)
        self.assertEqual(self.target.read_bytes(), self.content)
        self.assert_clean()
    def test_target_created_after_preview(self):
        p = self.preview()
        self.target.write_bytes(b"external\n")
        with self.assertRaises(FileExistsError):
            self.apply(p["approve_sha"])
        self.assertEqual(self.target.read_bytes(), b"external\n")
    def test_race_at_publication_atomic_no_clobber(self):
        p = self.preview()
        original = secure_files._patch_rename_noreplace
        def interloper(parent, source, destination):
            self.target.write_bytes(b"race winner\n")
            return original(parent, source, destination)
        with patch.object(secure_files, "_patch_rename_noreplace", side_effect=interloper):
            with self.assertRaises(FileExistsError):
                self.apply(p["approve_sha"])
        self.assertEqual(self.target.read_bytes(), b"race winner\n")
        self.assert_clean()
    def test_dangling_symlink_existing(self):
        p = self.preview()
        self.target.symlink_to(self.root/"missing.py")
        with self.assertRaises(FileExistsError):
            self.apply(p["approve_sha"])
        self.assertTrue(self.target.is_symlink())
        self.assertFalse((self.root/"missing.py").exists())
    def test_existing_directory_and_hardlink(self):
        self.target.mkdir()
        with self.assertRaises(FileExistsError):
            self.preview()
        self.target.rmdir()
        os.link(self.sibling, self.target)
        with self.assertRaises(FileExistsError):
            self.preview()
        self.assertEqual(self.sibling.read_bytes(), b"untouched\n")
    def test_parent_replaced_or_changed_mode(self):
        p = self.preview()
        src = self.target.parent
        src.chmod(0o700)
        with self.assertRaises(ValueError):
            self.apply(p["approve_sha"])
        src.chmod(0o755)
        p = self.preview()
        src.rename(self.root/"oldsrc")
        src.mkdir()
        with self.assertRaises(ValueError):
            self.apply(p["approve_sha"])
        self.assertFalse(self.target.exists())
        self.assertFalse((self.root/"oldsrc"/"demo.py").exists())
    def test_no_parent_creation_or_traversal(self):
        for name in ("missing/demo.py","src/../demo.py","../outside.py","/tmp/demo.py",
                     "src/.hidden.py","src/password.txt","src/file.bin"):
            with self.assertRaises((ValueError, OSError)):
                pp.preview(str(self.root), name, self.content, create=True)
        self.assertFalse((self.root/"missing").exists())
        self.assertFalse(self.target.exists())
    def test_parent_symlink(self):
        src = self.target.parent
        src.rename(self.root/"oldsrc")
        src.symlink_to(self.root/"oldsrc", target_is_directory=True)
        with self.assertRaises((ValueError, OSError)):
            self.preview()
        self.assertFalse((self.root/"oldsrc"/"demo.py").exists())
    def test_secret_binary_limits_and_complete_diff(self):
        for content in (b"password"+b"="+b"FAKEVALUE123\n", b"\x00", b"\xff", b"",
                        b"a"*65537, b"line\n"*1001, b"a"*4097, (b"a"*40+b"\n")*1000):
            with self.assertRaises((ValueError, UnicodeError)):
                self.preview(content)
        self.assertFalse(self.target.exists())
    def test_busy_directory(self):
        p = self.preview()
        with pp.target_scope(str(self.root), "src/demo.py"):
            with self.assertRaises(BlockingIOError):
                self.apply(p["approve_sha"])
        self.assertFalse(self.target.exists())
        self.apply(p["approve_sha"])
    def test_rename_unavailable_no_fallback(self):
        p = self.preview()
        with patch.object(secure_files, "_patch_rename_noreplace", side_effect=OSError("unsupported")):
            with self.assertRaises(OSError):
                self.apply(p["approve_sha"])
        self.assertFalse(self.target.exists())
        self.assert_clean()
    def test_failed_prepublication_sync(self):
        p = self.preview()
        with patch.object(secure_files.os, "fsync", side_effect=OSError("fictional failure")):
            with self.assertRaises(OSError):
                self.apply(p["approve_sha"])
        self.assertFalse(self.target.exists())
        self.assert_clean()
    def test_failed_postpublication_sync_uncertain_no_retry(self):
        p = self.preview()
        real_fsync = os.fsync
        calls = [0]
        def fail_second(fd):
            calls[0] += 1
            if calls[0] == 2:
                raise OSError("fictional directory sync failure")
            return real_fsync(fd)
        with patch.object(secure_files.os, "fsync", side_effect=fail_second):
            with self.assertRaises(OSError):
                self.apply(p["approve_sha"])
        self.assertEqual(self.target.read_bytes(), self.content)
        with self.assertRaises(FileExistsError):
            self.apply(p["approve_sha"])
        self.assert_clean()
    def test_cli_create_requires_separate_preview(self):
        cmd = [sys.executable, "-m", "glimmer_core.project_patch"]
        args = ["--create", "--root", str(self.root), "--file", "src/demo.py"]
        p = subprocess.run(cmd+["preview"]+args, input=self.content, capture_output=True, check=True)
        proof = json.loads(p.stdout)
        self.assertFalse(self.target.exists())
        bad = subprocess.run(cmd+["apply"]+args, input=self.content, capture_output=True)
        self.assertEqual(bad.returncode, 2)
        r = subprocess.run(cmd+["apply"]+args+["--approve-sha", proof["approve_sha"]],
                           input=self.content, capture_output=True, check=True)
        self.assertEqual(json.loads(r.stdout)["status"], "verified_created")
        self.assertEqual(self.target.read_bytes(), self.content)
        self.assert_clean()

if __name__ == "__main__":
    unittest.main()
