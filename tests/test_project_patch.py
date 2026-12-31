import os
import json
import subprocess
import sys
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import project_patch as pp
from glimmer_core import secure_files

class ProjectPatch(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.temp.name) / "project"
        self.root.mkdir()
        (self.root/"src").mkdir()
        self.target = self.root/"src"/"demo.py"
        self.before = b"def value():\n    return 3\n"
        self.after = b"def value():\n    return 4\n"
        self.target.write_bytes(self.before)
        self.target.chmod(0o640)
        self.sibling = self.root/"src"/"other.py"
        self.sibling.write_bytes(b"untouched\n")
    def tearDown(self):
        self.temp.cleanup()
    def preview(self, content=None, **kw):
        return pp.preview(str(self.root), "src/demo.py", self.after if content is None else content, **kw)
    def apply(self, token, content=None, **kw):
        return pp.apply(str(self.root), "src/demo.py", self.after if content is None else content, token, **kw)
    def test_exact_diff_preview_and_apply(self):
        current = self.target.stat()
        p = self.preview()
        self.assertIn("-    return 3\n", p["diff_lines"])
        self.assertIn("+    return 4\n", p["diff_lines"])
        self.assertEqual(p["before_sha256"], pp.sha(self.before))
        self.assertEqual(p["after_sha256"], pp.sha(self.after))
        self.assertEqual(self.target.read_bytes(), self.before)
        self.assertEqual(self.preview(), p)
        r = self.apply(p["approve_sha"])
        self.assertEqual(r["status"], "verified_replaced")
        self.assertEqual(self.target.read_bytes(), self.after)
        self.assertEqual(self.sibling.read_bytes(), b"untouched\n")
        st = self.target.stat()
        self.assertNotEqual(st.st_ino, current.st_ino)
        self.assertEqual(st.st_mode, current.st_mode)
        self.assertEqual((st.st_uid, st.st_gid), (current.st_uid, current.st_gid))
        self.assertEqual(set(x.name for x in self.target.parent.iterdir()), {"demo.py", "other.py"})
        with self.assertRaises(ValueError):
            self.apply(p["approve_sha"])
    def test_approval_binds_content_and_path(self):
        p = self.preview()
        with self.assertRaises(ValueError):
            self.apply(p["approve_sha"], b"replacement\n")
        with self.assertRaises(ValueError):
            pp.apply(str(self.root), "src/other.py", self.after, p["approve_sha"])
        self.assertEqual(self.target.read_bytes(), self.before)
        self.assertEqual(self.sibling.read_bytes(), b"untouched\n")
    def test_stale_content_and_same_bytes_new_inode(self):
        p = self.preview()
        self.target.write_bytes(b"new external content\n")
        with self.assertRaises(ValueError):
            self.apply(p["approve_sha"])
        self.target.unlink()
        self.target.write_bytes(self.before)
        self.target.chmod(0o640)
        with self.assertRaises(ValueError):
            self.apply(p["approve_sha"])
        self.assertEqual(self.target.read_bytes(), self.before)
    def test_stale_metadata(self):
        p = self.preview()
        self.target.chmod(0o600)
        with self.assertRaises(ValueError):
            self.apply(p["approve_sha"])
    def test_rollback_requires_new_approval_and_expected_hash(self):
        p = self.preview()
        self.apply(p["approve_sha"])
        with self.assertRaises(ValueError):
            self.preview(self.before, rollback=True)
        with self.assertRaises(ValueError):
            self.preview(self.before, rollback=True, expected_sha="0"*64)
        r = self.preview(self.before, rollback=True, expected_sha=pp.sha(self.after))
        with self.assertRaises(ValueError):
            self.apply(p["approve_sha"], self.before, rollback=True, expected_sha=pp.sha(self.after))
        self.apply(r["approve_sha"], self.before, rollback=True, expected_sha=pp.sha(self.after))
        self.assertEqual(self.target.read_bytes(), self.before)
    def test_negative_paths(self):
        for path in ("../escape.py", "src/../other.py", "/etc/passwd", "src/.hidden.py",
                     "src/password.txt", "src/a.pem", "src/missing.py", "src/foo.bin"):
            with self.assertRaises((ValueError, OSError)):
                pp.preview(str(self.root), path, self.after)
        self.assertFalse((self.root/"src"/"missing.py").exists())
    def test_symlink_and_hardlink_rejected(self):
        p = self.preview()
        self.target.unlink()
        self.target.symlink_to(self.sibling)
        with self.assertRaises((ValueError, OSError)):
            self.apply(p["approve_sha"])
        self.target.unlink()
        os.link(self.sibling, self.target)
        with self.assertRaises(ValueError):
            self.preview()
        self.assertEqual(self.sibling.read_bytes(), b"untouched\n")
    def test_parent_symlink_and_replacement(self):
        p = self.preview()
        src = self.root/"src"
        src.rename(self.root/"saved")
        src.symlink_to(self.root/"saved", target_is_directory=True)
        with self.assertRaises((ValueError, OSError)):
            self.apply(p["approve_sha"])
        src.unlink()
        src.mkdir()
        self.target.write_bytes(self.before)
        with self.assertRaises(ValueError):
            self.apply(p["approve_sha"])
        self.assertEqual((self.root/"saved"/"demo.py").read_bytes(), self.before)
    def test_unusual_permissions_and_metadata(self):
        self.target.chmod(0o666)
        with self.assertRaises(ValueError):
            self.preview()
        self.target.chmod(0o640)
        self.target.parent.chmod(0o777)
        with self.assertRaises(ValueError):
            self.preview()
        self.target.parent.chmod(0o755)
        try:
            os.setxattr(self.target, "user.fictional", b"fixture")
        except OSError:
            self.skipTest("Filesystem has no user xattrs")
        with self.assertRaises(ValueError):
            self.preview()
    def test_no_secret_binaries_or_oversize(self):
        secret = b"password"+b"="+b"FAKEVALUE123\n"
        for content in (secret, b"\0binary", b"\xff", b"", b"a"*65537, b"line\n"*1001,
                        b"a"*4097, "\u202e disguised".encode()):
            with self.assertRaises((ValueError, UnicodeError)):
                self.preview(content)
        self.target.write_bytes(secret)
        with self.assertRaises(ValueError):
            self.preview()
    def test_complete_diff_or_refusal(self):
        self.target.write_bytes(b"a\n"*1000)
        after = b"b"*40+b"\n"
        after *= 1000
        with self.assertRaises(ValueError):
            self.preview(after)
    def test_missing_final_newline_exact(self):
        self.target.write_bytes(b"x\n")
        p = self.preview(b"y")
        self.assertTrue(p["before_final_newline"])
        self.assertFalse(p["after_final_newline"])
        self.apply(p["approve_sha"], b"y")
        self.assertEqual(self.target.read_bytes(), b"y")
    def test_concurrent_cooperator_lock(self):
        p = self.preview()
        with pp.target_scope(str(self.root), "src/demo.py"):
            with self.assertRaises(BlockingIOError):
                self.apply(p["approve_sha"])
        self.assertEqual(self.target.read_bytes(), self.before)
        self.apply(p["approve_sha"])
    def test_change_during_preparation(self):
        p = self.preview()
        original = secure_files.patch_read_at
        touched = [False]
        def changed(parent, name, maximum):
            result = original(parent, name, maximum)
            if name.startswith(".glimmer-edit-") and not touched[0]:
                touched[0] = True
                self.target.write_bytes(b"external writer\n")
            return result
        with patch.object(secure_files, "patch_read_at", side_effect=changed):
            with self.assertRaises(ValueError):
                self.apply(p["approve_sha"])
        self.assertEqual(self.target.read_bytes(), b"external writer\n")
        self.assertFalse(list(self.target.parent.glob(".glimmer-edit-*")))
    def test_failed_rename_preserves_original(self):
        p = self.preview()
        with patch.object(secure_files.os, "replace", side_effect=OSError("fictional failure")):
            with self.assertRaises(OSError):
                self.apply(p["approve_sha"])
        self.assertEqual(self.target.read_bytes(), self.before)
        self.assertFalse(list(self.target.parent.glob(".glimmer-edit-*")))
    def test_post_rename_failure_not_claimed_verified(self):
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
        self.assertEqual(self.target.read_bytes(), self.after)
        with self.assertRaises(ValueError):
            self.apply(p["approve_sha"])
    def test_cli_preview_apply(self):
        command = [sys.executable, "-m", "glimmer_core.project_patch"]
        args = ["--root", str(self.root), "--file", "src/demo.py"]
        p = subprocess.run(command+["preview"]+args, input=self.after, capture_output=True, check=True)
        proof = json.loads(p.stdout)
        self.assertEqual(self.target.read_bytes(), self.before)
        failure = subprocess.run(command+["apply"]+args, input=self.after, capture_output=True)
        self.assertEqual(failure.returncode, 2)
        self.assertEqual(self.target.read_bytes(), self.before)
        applied = subprocess.run(command+["apply"]+args+["--approve-sha", proof["approve_sha"]],
                                 input=self.after, capture_output=True, check=True)
        self.assertEqual(json.loads(applied.stdout)["status"], "verified_replaced")
        self.assertEqual(self.target.read_bytes(), self.after)
    def test_invalid_approval_no_write(self):
        for token in ("", "f"*64, "invalid"):
            with self.assertRaises(ValueError):
                self.apply(token)
        self.assertEqual(self.target.read_bytes(), self.before)

if __name__ == "__main__":
    unittest.main()
