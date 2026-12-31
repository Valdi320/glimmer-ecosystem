import hashlib
import os
import pathlib
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import sql_qa as s

SPEC={"query":"SELECT amount FROM sales ORDER BY id","expected":{"columns":["amount"],"rows":[[10],[20],[None]]}}
class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=pathlib.Path(self.temp.name)/"sample.sqlite"
        # Test fixture only. Production code never opens an input database on host.
        with sqlite3.connect(self.path) as c:
            c.executescript("CREATE TABLE sales(id INTEGER PRIMARY KEY,amount INTEGER); INSERT INTO sales VALUES(1,10),(2,20),(3,NULL);")
        c.close()
        self.path.chmod(0o600)
        self.sha=hashlib.sha256(self.path.read_bytes()).hexdigest()
    def read(self,**kw):
        return s.snapshot_read(str(self.path),kw.get("sha",self.sha))
    def run_db(self,spec=SPEC,**kw):
        return s.snapshot_run(spec,str(self.path),self.sha,confirmed_closed=kw.get("closed",True),confirmed_read=kw.get("read",True))

class Validation(Fixture):
    def test_digest(self):
        self.assertEqual(hashlib.sha256(self.read()[0]).hexdigest(),self.sha)
    def test_wrong_hash(self):
        with self.assertRaises(ValueError):self.read(sha="0"*64)
    def test_permissions(self):
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):self.read()
    def test_symlink(self):
        p=self.path.with_name("link.sqlite");p.symlink_to(self.path)
        with self.assertRaises((ValueError,OSError)):s.snapshot_read(str(p),self.sha)
    def test_sidecars(self):
        for suffix in ("-wal","-shm","-journal"):
            p=self.path.with_name(self.path.name+suffix)
            p.symlink_to(self.path.with_name("missing"))
            with self.assertRaises(ValueError):self.read()
            p.unlink()
    def test_wal_header(self):
        data=bytearray(self.path.read_bytes());data[18:20]=b"\x02\x02"
        self.path.write_bytes(data)
        with self.assertRaises(ValueError):self.read(sha=hashlib.sha256(data).hexdigest())
    def test_invalid_file(self):
        self.path.write_bytes(b"not sqlite")
        with self.assertRaises(ValueError):self.read(sha=hashlib.sha256(b"not sqlite").hexdigest())
    def test_noncanonical(self):
        with self.assertRaises(ValueError):s.snapshot_read(str(self.path.parent)+"/./sample.sqlite",self.sha)
    def test_consent(self):
        with patch.object(s,"snapshot_read") as read:
            for kw in ({"closed":False},{"read":False}):
                with self.assertRaises(ValueError):self.run_db(**kw)
            read.assert_not_called()
    def test_setup_refused(self):
        with patch.object(s,"snapshot_read") as read:
            with self.assertRaises(ValueError):self.run_db(dict(SPEC,setup=""))
            read.assert_not_called()
    def test_change_during_execution(self):
        def fake(*a,**kw):
            self.path.write_bytes(self.path.read_bytes()+b"x")
            return {"status":"tests_pass","actual":{"private":"must not return"}}
        with patch.object(s,"_run",side_effect=fake):
            r=self.run_db()
        self.assertEqual(r,{"status":"snapshot_changed","database_sha256":self.sha})
    def test_sidecar_during_execution(self):
        def fake(*a,**kw):
            self.path.with_name(self.path.name+"-wal").touch()
            return {"status":"tests_pass"}
        with patch.object(s,"_run",side_effect=fake):
            self.assertEqual(self.run_db()["status"],"snapshot_changed")
    def test_same_bytes_replacement(self):
        def fake(*a,**kw):
            p=self.path.with_name("replacement");p.write_bytes(self.path.read_bytes());p.chmod(0o600);p.replace(self.path)
            return {"status":"tests_pass"}
        with patch.object(s,"_run",side_effect=fake):
            self.assertEqual(self.run_db()["status"],"snapshot_changed")

@unittest.skipUnless(os.environ.get("GLIMMER_SQL_REAL")=="1","Explicit real isolated SQLite fixture")
class Real(Fixture):
    def test_read_only(self):
        before=self.path.stat()
        result=self.run_db()
        self.assertEqual(result["status"],"tests_pass",result)
        self.assertEqual(result["database_sha256"],self.sha)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(),self.sha)
        self.assertEqual(self.path.stat().st_mtime_ns,before.st_mtime_ns)
        self.assertNotIn(str(self.path),str(result))
        self.assertEqual(list(self.path.parent.iterdir()),[self.path])
    def test_count_cte(self):
        r=self.run_db({"query":"WITH x AS (SELECT id FROM sales) SELECT count(*) AS n FROM x","expected":{"columns":["n"],"rows":[[3]]}})
        self.assertEqual(r["status"],"tests_pass",r)
    def test_corrupt_content(self):
        data=bytearray(self.path.read_bytes());data[100]=0
        self.path.write_bytes(data);self.sha=hashlib.sha256(data).hexdigest()
        self.assertEqual(self.run_db()["status"],"query_refused_or_failed")
    def test_write_refused(self):
        r=self.run_db(dict(SPEC,query="WITH x AS (SELECT 1) DELETE FROM sales RETURNING id"))
        self.assertEqual(r["status"],"query_refused_or_failed",r)
    def test_unapproved_schema(self):
        with sqlite3.connect(self.path) as c:c.execute("CREATE VIEW other AS SELECT * FROM sales")
        c.close();self.sha=hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.assertEqual(self.run_db()["status"],"query_refused_or_failed")
    def test_no_file_functions(self):
        for sql in ("SELECT readfile('/work/db.sqlite')","SELECT * FROM sqlite_schema","SELECT * FROM pragma_database_list"):
            self.assertEqual(self.run_db(dict(SPEC,query=sql))["status"],"query_refused_or_failed")

if __name__=="__main__":unittest.main()
