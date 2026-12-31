import concurrent.futures
import json
import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core.session_store import Store, LIMIT
from glimmer_core import secure_files

def user(text="fictional user"):
    return {"role": "user", "content": text}

def bot(text="fictional answer"):
    return {"role": "assistant", "content": text}

class Sessions(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.temp.name)
        self.store = Store(self.path/"sessions")
        self.store.initialize()

    def tearDown(self):
        self.temp.cleanup()

    def test_create_resume_append(self):
        record = self.store.create([user()])
        sid = record["id"]
        self.assertEqual(self.store.get(sid), record)
        self.assertEqual(self.store.append(sid,[bot()],1)["messages"],[user(),bot()])
        self.assertEqual(self.store.inspect()["sessions"][0]["count"],2)
        self.assertEqual(os.stat(self.store.path).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(self.store.path/(sid+".json")).st_mode & 0o777, 0o600)

    def test_stale_count(self):
        sid = self.store.create([user()])["id"]
        self.store.append(sid,[bot()],1)
        with self.assertRaises(ValueError):
            self.store.append(sid,[bot("other")],1)
        self.assertEqual(self.store.get(sid)["messages"],[user(),bot()])

    def test_simultaneous_append(self):
        sid = self.store.create([user()])["id"]
        def worker(n):
            try:
                self.store.append(sid,[bot(str(n))],1)
                return True
            except ValueError:
                return False
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(worker,range(2))),1)
        self.assertEqual(len(self.store.get(sid)["messages"]),2)

    def test_recover_preserves_corrupt_original(self):
        sid=self.store.create([user()])["id"]
        self.store.append(sid,[bot()],1)
        p=self.store.path/(sid+".json")
        p.write_bytes(b"corrupt")
        self.assertEqual(self.store.inspect()["invalid"],[sid])
        recovered=self.store.recover_previous(sid)
        self.assertNotEqual(recovered["id"],sid)
        self.assertEqual(recovered["messages"],[user()])
        self.assertEqual(p.read_bytes(),b"corrupt")

    def test_latest_previous_is_real_revision(self):
        sid=self.store.create([user()])["id"]
        self.store.append(sid,[bot()],1)
        self.store.append(sid,[user("next")],2)
        recovered=self.store.recover_previous(sid)
        self.assertEqual(recovered["messages"],[user(),bot()])

    def test_failed_replace_preserves_original(self):
        sid=self.store.create([user()])["id"]
        with patch.object(secure_files,"replace",side_effect=OSError("test interruption")):
            with self.assertRaises(OSError):
                self.store.append(sid,[bot()],1)
        self.assertEqual(self.store.get(sid)["messages"],[user()])
        self.assertEqual(self.store.recover_previous(sid)["messages"],[user()])

    def test_size_bound(self):
        sid=self.store.create([user()])["id"]
        with self.assertRaises(ValueError):
            self.store.append(sid,[bot("x"*LIMIT)],1)
        self.assertEqual(self.store.get(sid)["messages"],[user()])

    def test_invalid_records(self):
        for item in ([{"role":"system","content":"fiction"}],
                     [{"role":"tool","content":"fiction"}],
                     [dict(user(),metadata="fiction")],
                     [bot()]):
            with self.assertRaises(ValueError):
                self.store.create(item)

    def test_private_mode_required(self):
        self.store.path.chmod(0o755)
        with self.assertRaises(ValueError):
            self.store.inspect()

    def test_no_traversal_or_symlink(self):
        with self.assertRaises(ValueError):
            self.store.get("../anything")
        link=self.path/"link"
        link.symlink_to(self.store.path,target_is_directory=True)
        with self.assertRaises(OSError):
            Store(link).inspect()
        sid=self.store.create([user()])["id"]
        p=self.store.path/(sid+".json")
        p.unlink()
        (self.path/"outside").write_text("fiction")
        p.symlink_to(self.path/"outside")
        self.assertEqual(self.store.inspect()["invalid"],[sid])
        self.assertEqual((self.path/"outside").read_text(),"fiction")

    def test_hardlink_rejected(self):
        sid=self.store.create([user()])["id"]
        p=self.store.path/(sid+".json")
        os.link(p,self.path/"copy")
        self.assertEqual(self.store.inspect()["invalid"],[sid])

    def test_duplicate_key_rejected(self):
        sid=self.store.create([user()])["id"]
        p=self.store.path/(sid+".json")
        p.write_bytes(b'{"id":"a","id":"b"}')
        self.assertEqual(self.store.inspect()["invalid"],[sid])

    def test_migration(self):
        src=self.path/"legacy.json"
        raw=json.dumps({"id":"legacy-id","title":"fictional old title",
                        "messages":[{"role":"system","content":"fictional old system"},
                                    user("hello"),dict(bot(),irrelevant="legacy metadata")]})
        src.write_text(raw); src.chmod(0o600)
        migrated=self.store.import_legacy(src)
        self.assertEqual(migrated["messages"],[user("hello"),bot()])
        self.assertEqual(src.read_text(),raw)

    def test_migration_rejects_nontext(self):
        src=self.path/"legacy.json"
        src.write_text(json.dumps({"messages":[{"role":"user","content":[{"type":"text","text":"fiction"}]}]}))
        src.chmod(0o600)
        with self.assertRaises(ValueError):
            self.store.import_legacy(src)
        self.assertEqual(self.store.inspect()["sessions"],[])

if __name__ == "__main__":
    unittest.main()
