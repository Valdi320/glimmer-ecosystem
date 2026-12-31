import hashlib
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import installer

class InstallerTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.base=pathlib.Path(self.temp.name)
        self.src=self.base/"src"; self.src.mkdir()
        self.prefix=self.base/"versions";self.prefix.mkdir()
        (self.src/"glimmer_core").mkdir()
        (self.src/"glimmer_core/__init__.py").write_bytes(b'__version__="0.1.0rc1"\n')
        (self.src/"glimmer").write_bytes(b"fixture launcher")
        self.addCleanup(self.temp.cleanup)
        self.digest=self.manifest()
    def manifest(self):
        raw=b"".join(hashlib.sha256(p.read_bytes()).hexdigest().encode()+b"  "+p.relative_to(self.src).as_posix().encode()+b"\n" for p in sorted(self.src.rglob("*")) if p.is_file() and p.name!="MANIFEST.sha256")
        (self.src/"MANIFEST.sha256").write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()
    def test_install_and_no_overwrite(self):
        p=installer.install(self.src,self.prefix,self.digest)
        self.assertEqual((p/"glimmer").read_bytes(),b"fixture launcher")
        self.assertEqual((p/"glimmer").stat().st_mode&0o777,0o700)
        with self.assertRaises(FileExistsError):installer.install(self.src,self.prefix,self.digest)
        self.assertEqual(list(self.prefix.iterdir()),[p])
    def test_manifest_digest(self):
        with self.assertRaises(ValueError):installer.install(self.src,self.prefix,"0"*64)
        self.assertFalse(list(self.prefix.iterdir()))
    def test_modified_file(self):
        (self.src/"glimmer").write_bytes(b"changed")
        with self.assertRaises(ValueError):installer.install(self.src,self.prefix,self.digest)
        self.assertFalse(list(self.prefix.iterdir()))
    def test_extra_file(self):
        (self.src/"extra").write_text("private")
        with self.assertRaises(ValueError):installer.verify_tree(self.src,self.digest)
    def test_missing_file(self):
        (self.src/"glimmer").unlink()
        with self.assertRaises(ValueError):installer.verify_tree(self.src,self.digest)
    def test_traversal(self):
        for p in ("../escape","a/../b","/absolute",".git/config","a//b","a\\b"):
            with self.assertRaises(ValueError):installer.safe_path(p)
    def test_symlink(self):
        p=self.src/"glimmer";p.unlink();p.symlink_to(self.src/"glimmer_core/__init__.py")
        with self.assertRaises((ValueError,OSError)):installer.verify_tree(self.src,self.digest)
    def test_hardlink(self):
        import os
        os.link(self.src/"glimmer",self.base/"outside")
        with self.assertRaises(ValueError):installer.verify_tree(self.src,self.digest)
    def test_existing_version_untouched_on_failure(self):
        with patch.object(installer,"rename_no_replace",side_effect=OSError("simulated failure")):
            with self.assertRaises(OSError):installer.install(self.src,self.prefix,self.digest)
        self.assertFalse(list(self.prefix.iterdir()))
    def test_version_selection_preserves_previous(self):
        old=installer.install(self.src,self.prefix,self.digest)
        (self.src/"glimmer_core/__init__.py").write_bytes(b'__version__="0.1.0rc2"\n')
        new=installer.install(self.src,self.prefix,self.manifest())
        self.assertNotEqual(old,new)
        self.assertEqual((old/"glimmer").read_bytes(),(new/"glimmer").read_bytes())
    def test_prefix_symlink_refused(self):
        p=self.base/"link";p.symlink_to(self.prefix,target_is_directory=True)
        with self.assertRaises(OSError):installer.install(self.src,p,self.digest)
    def test_no_replace_at_publish(self):
        current=installer.rename_no_replace
        def contested(parent,old,new):
            import os
            os.mkdir(new,dir_fd=parent)
            current(parent,old,new)
        with patch.object(installer,"rename_no_replace",side_effect=contested):
            with self.assertRaises(OSError):installer.install(self.src,self.prefix,self.digest)
        self.assertEqual(len(list(self.prefix.iterdir())),1)
        self.assertEqual(list(next(self.prefix.iterdir()).iterdir()),[])
