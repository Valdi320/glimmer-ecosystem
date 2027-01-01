import hashlib,json,os,pathlib,subprocess,sys,tempfile,unittest
from unittest.mock import patch
from glimmer_core import image_latest as m
PNG=b'\x89PNG\r\n\x1a\nfictional signature fixture'
JPEG=b'\xff\xd8\xfffixture\xff\xd9'
WEBP=b'RIFF'+(8).to_bytes(4,'little')+b'WEBPdata'
class Latest(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=pathlib.Path(self.tmp.name)
 def image(self,name,raw=PNG,t=100):
  p=self.p/name;p.write_bytes(raw);os.utime(p,ns=(t,t));return p
 def get(self,**kwargs):return m.latest(str(self.p),confirm=True,**kwargs)
 def test_latest_verified_signature(self):
  self.image('old.png',t=100);self.image('new.jpg',JPEG,200);self.image('newest.webp',WEBP,300);r=self.get();self.assertEqual(r['results'][0]['path'],'newest.webp');self.assertEqual(r['results'][0]['sha256'],hashlib.sha256(WEBP).hexdigest());self.assertFalse(r['image_decoded']);self.assertFalse(r['model_disclosure'])
 def test_result_limit_stops_reads(self):
  for i in range(5):self.image(f'{i}.png',t=100+i)
  for limit in range(1,6):
   r=self.get(limit=limit);self.assertEqual([x['path'] for x in r['results']],[f'{i}.png' for i in reversed(range(5-limit,5))]);self.assertEqual(r['checked'],limit);self.assertEqual(r['selection_complete'],limit==5)
 def test_limit_with_invalid_candidates(self):
  self.image('bad.png',b'wrong',300);self.image('good.png',t=200);self.image('older.png',t=100);r=self.get(limit=1);self.assertEqual([x['path'] for x in r['results']],['good.png']);self.assertEqual(r['checked'],2);self.assertFalse(r['selection_complete'])
 def test_cli_enforces_limit(self):
  self.image('old.png',t=100);self.image('new.png',t=200);cwd=pathlib.Path(__file__).resolve().parents[1];r=json.loads(subprocess.check_output([sys.executable,'-B','-m','glimmer_core','image-latest','--root',str(self.p),'--limit','1','--confirm-inspection'],cwd=cwd,text=True));self.assertEqual([x['path'] for x in r['results']],['new.png']);self.assertEqual(r['checked'],1)
 def test_invalid_falls_back_to_older(self):
  self.image('valid.png',t=100);self.image('bad.png',b'wrong',t=200);r=self.get();self.assertEqual(r['results'][0]['path'],'valid.png');self.assertEqual(r['invalid_signatures'],1)
 def test_fixed_read_bound(self):
  self.image('older.png',t=1)
  for i in range(6):self.image(f'bad{i}.png',b'wrong',100+i)
  r=self.get();self.assertEqual(r['checked'],5);self.assertEqual(r['results'],[]);self.assertFalse(r['selection_complete'])
 def test_tie_deterministic(self):
  self.image('b.png');self.image('a.png');r=self.get(limit=2);self.assertEqual([x['path'] for x in r['results']],['a.png','b.png']);self.assertTrue(r['selection_complete'])
 def test_symlink_hardlink_hidden_and_nested_ignored(self):
  p=self.image('source.png');os.link(p,self.p/'hard.png');(self.p/'alias.png').symlink_to(p);self.image('.hidden.png');self.image('valid.png',t=50);(self.p/'nested').mkdir();(self.p/'nested'/'ignore.png').write_bytes(PNG);r=self.get();self.assertEqual([x['path'] for x in r['results']],['valid.png']);self.assertEqual(r['excluded'],5)
 def test_no_result(self):
  self.image('x.txt');self.assertEqual(self.get()['results'],[])
 def test_entry_bound(self):
  for i in range(m.MAX_ENTRIES+1):(self.p/f'f{i}.txt').touch()
  with self.assertRaises(ValueError):self.get()
 def test_explicit_and_limit(self):
  with self.assertRaises(ValueError):m.latest(str(self.p))
  for n in (False,0,6):
   with self.assertRaises(ValueError):self.get(limit=n)
 def test_change_during_read_detected(self):
  self.image('x.png');orig=m.secure_files.read_at
  def change(fd,name,*a,**kw):
   r=orig(fd,name,*a,**kw)
   if name=='x.png':(self.p/'x.png').write_bytes(PNG+b'race')
   return r
  with patch.object(m.secure_files,'read_at',side_effect=change),self.assertRaises(ValueError):self.get()
 def test_new_candidate_during_read_detected(self):
  self.image('x.png');orig=m.secure_files.read_at
  def change(fd,name,*a,**kw):
   self.image('new.png',t=500);return orig(fd,name,*a,**kw)
  with patch.object(m.secure_files,'read_at',side_effect=change),self.assertRaises(ValueError):self.get()
 def test_cli(self):
  self.image('x.png');cwd=pathlib.Path(__file__).resolve().parents[1];r=json.loads(subprocess.check_output([sys.executable,'-B','-m','glimmer_core','image-latest','--root',str(self.p),'--confirm-inspection'],cwd=cwd,text=True));self.assertEqual(r['results'][0]['path'],'x.png')
if __name__=='__main__':unittest.main()
