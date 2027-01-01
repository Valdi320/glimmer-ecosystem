import hashlib,pathlib,tempfile,unittest
from glimmer_core import secure_files
class LegacyTransfer(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.p=pathlib.Path(self.t.name);self.s=self.p/'source.txt';self.d=self.p/'dest.txt';self.raw=b'fixture';self.s.write_bytes(self.raw);self.h=hashlib.sha256(self.raw).hexdigest()
 def test_no_move_even_same_filesystem(self):
  with self.assertRaises(ValueError):secure_files.transfer_verified(self.s,self.d,self.h,move=True)
  self.assertEqual(self.s.read_bytes(),self.raw);self.assertFalse(self.d.exists())
 def test_bad_hash_no_copy(self):
  with self.assertRaises(ValueError):secure_files.transfer_verified(self.s,self.d,'0'*64)
  self.assertFalse(self.d.exists());self.assertEqual(self.s.read_bytes(),self.raw)
 def test_bound(self):
  with self.assertRaises(ValueError):secure_files.transfer_verified(self.s,self.d,self.h,maximum=1)
  self.assertFalse(self.d.exists())
 def test_exact_copy_preserves_source_no_overwrite(self):
  self.assertEqual(secure_files.transfer_verified(self.s,self.d,self.h),(len(self.raw),self.h,True));self.assertEqual(self.s.read_bytes(),self.raw);self.assertEqual(self.d.read_bytes(),self.raw)
  with self.assertRaises(FileExistsError):secure_files.transfer_verified(self.s,self.d,self.h)
if __name__=='__main__':unittest.main()
