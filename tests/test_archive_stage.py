import hashlib,io,os,pathlib,stat,tarfile,tempfile,unittest,zipfile
from unittest.mock import patch
from glimmer_core import archive_extract_worker as w,archive_stage as a
class Worker(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="archive-stage-");self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.output=self.root/"output"
    def zip(self,items):
        f=self.root/"input.zip"
        with zipfile.ZipFile(f,"w") as z:
            for name,data,mode in items:
                i=zipfile.ZipInfo(name);i.external_attr=mode<<16;z.writestr(i,data)
        return f
    def test_inert_zip(self):
        p=self.zip([("folder/file.txt",b"data",stat.S_IFREG|0o755)])
        self.assertEqual(w.extract(p,self.output,"zip"),{"files":1,"bytes":4})
        self.assertEqual((self.output/"folder/file.txt").stat().st_mode&0o777,0o600)
    def test_traversal_and_special(self):
        for i,(name,mode) in enumerate((("../escape",stat.S_IFREG),("/absolute",stat.S_IFREG),("folder\\escape",stat.S_IFREG),("link",stat.S_IFLNK),("fifo",stat.S_IFIFO))):
            p=self.zip([(name,b"bad",mode)])
            with self.subTest(name=name),self.assertRaises(ValueError):w.extract(p,self.root/f"out{i}","zip")
        self.assertFalse((self.root/"escape").exists())
    def test_duplicate_and_conflict(self):
        p=self.zip([("folder",b"file",stat.S_IFREG),("folder/sub",b"bad",stat.S_IFREG)])
        with self.assertRaises((ValueError,OSError)):w.extract(p,self.output,"zip")
    def test_limits(self):
        p=self.zip([("a",b"1234",stat.S_IFREG)])
        with patch.object(w,"MAX_FILE",3),self.assertRaises(ValueError):w.extract(p,self.output,"zip")
        with patch.object(w,"MAX_TOTAL",3),self.assertRaises(ValueError):w.extract(p,self.root/"out2","zip")
    def test_tar_link_refused(self):
        p=self.root/"input.tar.gz"
        with tarfile.open(p,"w:gz") as t:
            m=tarfile.TarInfo("link");m.type=tarfile.LNKTYPE;m.linkname="elsewhere";t.addfile(m)
        with self.assertRaises(ValueError):w.extract(p,self.output,"tar.gz")
class Review(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="archive-stage-");self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.dest=self.root/"dest";self.dest.mkdir()
        self.path=self.root/"input.zip"
        with zipfile.ZipFile(self.path,"w") as z:z.writestr("a.txt",b"data")
        raw=self.path.read_bytes();self.req={"archive":str(self.path),"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),"format":"zip","name":"output"}
    def test_preview_no_sandbox(self):
        with patch.object(a.q,"run_isolated") as run:
            p=a.preview(self.req,str(self.dest));run.assert_not_called();self.assertFalse(p["extraction_performed"])
    def test_hash_and_approval(self):
        p=a.preview(self.req,str(self.dest))
        with self.assertRaises(ValueError):a.extract(self.req,str(self.dest),p["approval"])
        with self.assertRaises(ValueError):a.extract(self.req|{"name":"changed"},str(self.dest),p["approval"],confirm=True)
        self.path.write_bytes(b"corrupt")
        with self.assertRaises(ValueError):a.preview(self.req,str(self.dest))
    def test_existing(self):
        (self.dest/"output").mkdir()
        with self.assertRaises(FileExistsError):a.preview(self.req,str(self.dest))
@unittest.skipUnless(os.environ.get("GLIMMER_ARCHIVE_REAL")=="1","Explicit real isolated archive test")
class Real(unittest.TestCase):
    def setUp(self):Review.setUp(self)
    def test_actual_zip(self):
        plan=a.preview(self.req,str(self.dest));r=a.extract(self.req,str(self.dest),plan["approval"],confirm=True)
        self.assertEqual(r["status"],"extracted_inert");self.assertEqual((self.dest/"output/a.txt").read_bytes(),b"data")
        self.assertFalse(r["executed"]);self.assertFalse(r["network_used"])
        self.assertEqual((self.dest/"output/a.txt").stat().st_mode&0o777,0o600)
    def test_actual_tar(self):
        path=self.root/"input.tar.gz"
        with tarfile.open(path,"w:gz") as t:
            m=tarfile.TarInfo("folder/file");m.size=4;m.mode=0o755;t.addfile(m,io.BytesIO(b"data"))
        raw=path.read_bytes();req={"archive":str(path),"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),"format":"tar.gz","name":"tar-output"}
        p=a.preview(req,str(self.dest));r=a.extract(req,str(self.dest),p["approval"],confirm=True)
        self.assertEqual(r["status"],"extracted_inert");self.assertEqual((self.dest/"tar-output/folder/file").read_bytes(),b"data")
    def test_actual_malicious_archive(self):
        with zipfile.ZipFile(self.path,"w") as z:z.writestr("../escape.txt",b"bad")
        raw=self.path.read_bytes();req=self.req|{"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)}
        p=a.preview(req,str(self.dest))
        with self.assertRaises(ValueError):a.extract(req,str(self.dest),p["approval"],confirm=True)
        self.assertEqual(list(self.dest.iterdir()),[]);self.assertFalse((self.root/"escape.txt").exists())
