import os,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import image_engine as e,image_plan,secure_files,session_transfer
from test_image_plan import DATA

class Batch(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.dest=self.root/"batch"
    def publish(self,payloads):
        with secure_files.directory_fd(self.root) as fd:
            return e.save_batch(fd,self.dest,session_transfer.destination_identity(fd),payloads)
    def test_batch_atomic_directory(self):
        paths=self.publish([b"first",b"second"])
        self.assertEqual([pathlib.Path(x).read_bytes() for x in paths],[b"first",b"second"])
        self.assertEqual(sorted(x.name for x in self.dest.iterdir()),["image-01.png","image-02.png"])
        self.assertEqual([x.name for x in self.root.iterdir()],["batch"])
    def test_refuse_existing(self):
        self.dest.mkdir();(self.dest/"old.png").write_bytes(b"old")
        with self.assertRaises(FileExistsError):self.publish([b"first",b"second"])
        self.assertEqual((self.dest/"old.png").read_bytes(),b"old")
        self.assertEqual(len(list(self.dest.iterdir())),1)
    def test_racing_destination(self):
        real=secure_files._patch_rename_noreplace
        def race(fd,src,dst):
            if dst=="batch":
                os.mkdir(dst,dir_fd=fd);(self.dest/"original").write_bytes(b"keep")
            return real(fd,src,dst)
        with patch.object(secure_files,"_patch_rename_noreplace",side_effect=race):
            with self.assertRaises(FileExistsError):self.publish([b"first",b"second"])
        self.assertEqual((self.dest/"original").read_bytes(),b"keep")
        self.assertEqual(sorted(x.name for x in self.root.iterdir()),["batch"])
    def test_failure_does_not_publish(self):
        real=secure_files.patch_create_at
        def fail(fd,name,*args,**kw):
            if name=="image-02.png":raise RuntimeError("interrupted")
            return real(fd,name,*args,**kw)
        with patch.object(secure_files,"patch_create_at",side_effect=fail):
            with self.assertRaises(RuntimeError):self.publish([b"first",b"second"])
        self.assertFalse(self.dest.exists());self.assertEqual(list(self.root.iterdir()),[])
    def test_batch_count_argv(self):
        plan=image_plan.plan(DATA|{"count":3});args=e.command(plan,(self.root,[],[self.root/"a",self.root/"b",self.root/"c"],[]),self.dest,())
        self.assertEqual(args[-2:],["--batch-count","3"])
    def test_output_count_and_filename(self):
        d=self.root/"out";d.mkdir();(d/"foto_0.png").write_bytes(b"fake")
        with self.assertRaises(ValueError):e.verified_batch(d,image_plan.plan(DATA|{"count":2}))
        (d/"malicious.png").write_bytes(b"fake")
        with self.assertRaises(ValueError):e.verified_batch(d,image_plan.plan(DATA|{"count":2}))
    def test_fresh_directory_names(self):
        with secure_files.directory_fd(self.root) as fd:
            (self.root/"new-file").write_bytes(b"data")
            self.assertEqual(e.fresh_names(fd),["new-file"])
