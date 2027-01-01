import hashlib,ipaddress,os,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import artifact_fetch as a
RAW=b"arbitrary inert fixture bytes\0\xff"
REQ={"url":"https://software.example.org/releases/file.bin","sha256":hashlib.sha256(RAW).hexdigest(),"bytes":len(RAW),"name":"fixture.bin"}
class Artifact(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="artifact-");self.addCleanup(self.temp.cleanup)
        self.dest=pathlib.Path(self.temp.name)/"downloads";self.dest.mkdir(mode=0o700)
    def preview(self,q=REQ):return a.preview(q,str(self.dest))
    def acquire(self,q=REQ,p=None,fetcher=lambda req:RAW,confirm=True):
        return a.acquire(q,str(self.dest),p or self.preview(q)["approval"],confirm_public_fetch=confirm,fetcher=fetcher)
    def test_preview_no_network(self):
        with patch.object(a.web,"resolve") as f,patch.object(a,"download") as down:
            p=self.preview();f.assert_not_called();down.assert_not_called()
        self.assertFalse(p["network_performed"]);self.assertEqual(list(self.dest.iterdir()),[])
    def test_verified_noexec(self):
        r=self.acquire();self.assertEqual(r["status"],"acquired");self.assertFalse(r["executed"]);self.assertFalse(r["publisher_trust_verified"])
        p=self.dest/REQ["name"];self.assertEqual(p.read_bytes(),RAW);self.assertEqual(p.stat().st_mode&0o777,0o600)
    def test_mismatch_and_no_write(self):
        for raw in (RAW+b"!",b"x"*len(RAW)):
            with self.subTest(raw=raw),self.assertRaises(ValueError):self.acquire(fetcher=lambda req:raw)
        self.assertEqual(list(self.dest.iterdir()),[])
    def test_existing_and_no_confirmation(self):
        with self.assertRaises(ValueError):self.acquire(confirm=False)
        plan=self.preview();p=self.dest/REQ["name"];p.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):self.acquire(p=plan["approval"])
        self.assertEqual(p.read_bytes(),b"existing")
    def test_changed_review(self):
        p=self.preview()
        with self.assertRaises(ValueError):self.acquire(REQ|{"name":"other.bin"},p=p["approval"])
        self.assertEqual(list(self.dest.iterdir()),[])
    def test_race_destination_exists(self):
        def changed(req):(self.dest/REQ["name"]).write_bytes(b"other");return RAW
        with self.assertRaises(FileExistsError):self.acquire(fetcher=changed)
        self.assertEqual((self.dest/REQ["name"]).read_bytes(),b"other")
    def test_destination_identity_changed(self):
        p=self.preview();self.dest.rename(self.dest.with_name("before"));self.dest.mkdir()
        with self.assertRaises(ValueError):self.acquire(p=p["approval"])
    def test_invalid_requests(self):
        for q in (REQ|{"url":"http://software.example.org/x"},REQ|{"url":"https://software.example.org/x?token=abc"},REQ|{"url":"https://127.0.0.1/x"},REQ|{"name":"../escape"},REQ|{"sha256":"x"},REQ|{"bytes":a.MAX_BYTES+1},REQ|{"bytes":True}):
            with self.subTest(q=q),self.assertRaises(ValueError):self.preview(q)
    def test_transport(self):
        req=a.normalize(REQ);ip=ipaddress.ip_address("93.184.216.34")
        meta=b"200\n93.184.216.34\n"
        self.assertEqual(a.validate_response(req,ip,meta,b"HTTP/2 200\r\nContent-Encoding: identity\r\n",RAW),RAW)
        for m,h in ((b"302\n93.184.216.34\n",b""),(b"200\n93.184.216.35\n",b""),(meta,b"Content-Encoding: gzip\r\n")):
            with self.assertRaises(ValueError):a.validate_response(req,ip,m,h,RAW)
        args=a.curl_args(req,ip,self.dest)
        self.assertIn("--noproxy",args);self.assertIn("--resolve",args);self.assertNotIn("--location",args);self.assertIn("--disable",args)
        with self.assertRaises(ValueError):a.curl_args(req,ipaddress.ip_address("127.0.0.1"),self.dest)
    def test_unsafe_parent(self):
        self.dest.chmod(0o777)
        with self.assertRaises(ValueError):self.preview()
        self.dest.chmod(0o700)
        link=self.dest.with_name("link");link.symlink_to(self.dest)
        with self.assertRaises(OSError):a.preview(REQ,str(link))
    def test_atomic_no_replace_cleanup(self):
        plan=self.preview()
        def race(parent,old,new):
            fd=os.open(new,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600,dir_fd=parent)
            with os.fdopen(fd,"wb") as f:f.write(b"existing")
            raise FileExistsError("simulated race")
        with patch.object(a.installer,"rename_no_replace",side_effect=race),self.assertRaises(FileExistsError):
            self.acquire(p=plan["approval"])
        self.assertEqual(list(self.dest.iterdir()),[self.dest/REQ["name"]])
        self.assertEqual((self.dest/REQ["name"]).read_bytes(),b"existing")

@unittest.skipUnless(os.environ.get("GLIMMER_ARTIFACT_REAL")=="1","Explicit public artifact network test")
class Real(unittest.TestCase):
    def test_public_pinned_artifact(self):
        with tempfile.TemporaryDirectory(prefix="artifact-real-") as tmp:
            dest=pathlib.Path(tmp)/"downloads";dest.mkdir()
            req={"url":"https://raw.githubusercontent.com/Valdi320/glimmer-ecosystem/9912751db4f4b09cb1b6273141397e7fe9a1e62b/README.md",
                 "sha256":"ded3e1599c7349342fa0752ef835226a38c13db9bf5d1ef1e792569352285c2a","bytes":7484,"name":"public-readme.md"}
            p=a.preview(req,str(dest));r=a.acquire(req,str(dest),p["approval"],confirm_public_fetch=True)
            self.assertEqual(r["status"],"acquired")
            self.assertEqual(hashlib.sha256((dest/req["name"]).read_bytes()).hexdigest(),req["sha256"])
            self.assertFalse(r["executed"]);self.assertFalse(r["publisher_trust_verified"])
