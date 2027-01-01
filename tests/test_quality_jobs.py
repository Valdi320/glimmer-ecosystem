import json,os,pathlib,subprocess,sys,tempfile,threading,unittest,uuid
from unittest.mock import patch
from glimmer_core import quality_jobs as jobs,quality_dispatch as q

def request():return {'tool':'kani','spec':{'source':'fn double(x:u8)->u16 {(x as u16)*2}','proofs':[{'parameters':[{'name':'x','type':'u8'}],'statement':'double(x)==(x as u16)+(x as u16)'}]},'runtime':{'root':'/tmp/fixture/kani','expected_sha':'0'*64,'rust_toolchain':'/tmp/fixture/rust'}}
def result(r,status='proofs_pass'):return {'tool':r['tool'],'approval':q.preview(r)['approval'],'status':status,'execution_performed':True,'adapter_result':{'status':status,'output':'SYNTHETIC_DIAGNOSTIC'},'universal_correctness_certified':False}
class JobTest(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.path=pathlib.Path(self.t.name)/'job-store';self.j=jobs.Jobs(self.path);self.j.initialize();self.r=request();self.a=q.preview(self.r)['approval'];self.id=uuid.uuid4().hex
  try:
   fd=os.open(str(self.path),os.O_TMPFILE|os.O_RDWR,0o600);os.close(fd)
  except OSError:self.skipTest('Filesystem has no anonymous inode support')
 def start(self):return self.j.start(self.id,self.r,self.a,confirm=True)
 def test_no_confirmation_or_mismatch(self):
  with patch.object(q,'run') as f:
   with self.assertRaises(ValueError):self.j.start(self.id,self.r,self.a)
   with self.assertRaises(ValueError):self.j.start(self.id,self.r,'1'*64,confirm=True)
   f.assert_not_called();self.assertEqual(self.j.status(self.id)['status'],'unknown')
 def test_success_and_exact_repeat(self):
  with patch.object(q,'run',return_value=result(self.r)) as f:
   r,rc=self.start();self.assertEqual(rc,0);self.assertEqual(r['adapter_status'],'proofs_pass');self.assertNotIn('SYNTHETIC',json.dumps(r));self.assertEqual(self.start()[0]['status'],'duplicate_no_execution');f.assert_called_once()
  new=jobs.Jobs(self.path);self.assertEqual(new.status(self.id,show=True)['result'],result(self.r));self.assertTrue(all(x.stat().st_mode&0o777==0o600 for x in self.path.iterdir()))
 def test_duplicate_id_other_request(self):
  with patch.object(q,'run',return_value=result(self.r)) as f:
   self.start();r=request();r['runtime']['expected_sha']='1'*64
   with self.assertRaises(ValueError):self.j.start(self.id,r,q.preview(r)['approval'],confirm=True)
   f.assert_called_once()
 def test_underlying_negative_not_pass(self):
  with patch.object(q,'run',return_value=result(self.r,'failed_or_unconfirmed')):
   r,rc=self.start();self.assertEqual(rc,3);self.assertEqual(r['adapter_status'],'failed_or_unconfirmed')
 def test_adapter_exception_no_retry(self):
  with patch.object(q,'run',side_effect=RuntimeError('PRIVATE_ERROR')) as f:
   r,rc=self.start();self.assertEqual((r['status'],rc),('unconfirmed',3));self.assertEqual(self.start()[0]['status'],'duplicate_no_execution');f.assert_called_once();self.assertNotIn('PRIVATE_ERROR',json.dumps(self.j.status(self.id,show=True)))
 def test_oversized_result_not_pass(self):
  x=result(self.r);x['adapter_result']['output']='x'*jobs.MAX_RECEIPT
  with patch.object(q,'run',return_value=x):r,rc=self.start();self.assertEqual((r['status'],rc),('unconfirmed',3))
 def test_interrupted_no_automatic_retry(self):
  with patch.object(q,'run',side_effect=KeyboardInterrupt):
   with self.assertRaises(KeyboardInterrupt):self.start()
  self.assertEqual(self.j.status(self.id)['status'],'reserved_or_interrupted')
  with patch.object(q,'run') as f:self.assertEqual(self.start()[0]['status'],'duplicate_no_execution');f.assert_not_called()
 def test_status_while_busy_and_second_job_rejected(self):
  entered=threading.Event();release=threading.Event();finished=[]
  def run(*a,**k):entered.set();self.assertTrue(release.wait(3));return result(self.r)
  with patch.object(q,'run',side_effect=run) as f:
   t=threading.Thread(target=lambda:finished.append(self.start()));t.start()
   try:
    self.assertTrue(entered.wait(2));self.assertEqual(self.j.status(self.id)['status'],'reserved_or_interrupted')
    with self.assertRaises(BlockingIOError):self.j.start(uuid.uuid4().hex,self.r,self.a,confirm=True)
   finally:release.set();t.join(4)
   self.assertEqual(f.call_count,1);self.assertEqual(finished[0][1],0)
 def test_corrupt_and_linked_reservation(self):
  p=self.path/(self.id+'.reserved.json');outside=pathlib.Path(self.t.name)/'outside';outside.write_text('{}');outside.chmod(0o600)
  for create in (lambda:p.symlink_to(outside),lambda:os.link(outside,p),lambda:p.write_text('{}')):
   create()
   with self.assertRaises((ValueError,OSError)):self.j.status(self.id)
   p.unlink()
  self.assertEqual(outside.read_text(),'{}')
 def test_receipt_digest_tamper(self):
  with patch.object(q,'run',return_value=result(self.r)):self.start()
  p=self.path/(self.id+'.receipt.json');r=json.loads(p.read_bytes());r['result']['status']='tests_pass';p.write_bytes(jobs.encode(r))
  with self.assertRaises(ValueError):self.j.status(self.id)
 def test_preexisting_receipt_refused(self):
  p=self.path/(self.id+'.receipt.json');p.write_bytes(b'{}');p.chmod(0o600)
  with patch.object(q,'run') as f:
   with self.assertRaises(ValueError):self.start()
   f.assert_not_called()
 def test_failed_reservation_no_call(self):
  with patch.object(jobs,'publish',side_effect=OSError('synthetic fault')),patch.object(q,'run') as f:
   with self.assertRaises(OSError):self.start()
   f.assert_not_called()
 def test_failed_receipt_no_retry(self):
  original=jobs.publish
  def fail(p,n,r):
   if n.endswith('.receipt.json'):raise OSError('synthetic fault')
   return original(p,n,r)
  with patch.object(jobs,'publish',side_effect=fail),patch.object(q,'run',return_value=result(self.r)) as f:
   with self.assertRaises(OSError):self.start()
   self.assertEqual(self.start()[0]['status'],'duplicate_no_execution');f.assert_called_once()
 def test_real_process_exit_preserves_reservation(self):
  cwd=pathlib.Path(__file__).resolve().parents[1];script="import os,json,sys; from glimmer_core import quality_jobs as j,quality_dispatch as q; q.run=lambda *a,**k:os._exit(77); j.Jobs(sys.argv[1]).start(sys.argv[2],json.loads(sys.argv[3]),sys.argv[4],confirm=True)"
  p=subprocess.run([sys.executable,'-B','-c',script,str(self.path),self.id,json.dumps(self.r),self.a],cwd=cwd);self.assertEqual(p.returncode,77);self.assertEqual(self.j.status(self.id)['status'],'reserved_or_interrupted')
  with patch.object(q,'run') as f:self.assertEqual(self.start()[0]['status'],'duplicate_no_execution');f.assert_not_called()
 def test_no_source_or_diagnostics_in_reservation(self):
  with patch.object(q,'run',return_value=result(self.r)):self.start()
  raw=(self.path/(self.id+'.reserved.json')).read_text();self.assertNotIn('double',raw);self.assertNotIn('/tmp/fixture',raw);self.assertNotIn('DIAGNOSTIC',raw)
 def test_store_limit(self):
  with patch.object(jobs,'MAX_JOBS',1),patch.object(q,'run',return_value=result(self.r)) as f:
   self.start()
   with self.assertRaises(ValueError):self.j.start(uuid.uuid4().hex,self.r,self.a,confirm=True)
   f.assert_called_once()
 def test_real_cli_fail_closed_missing_runtime(self):
  cwd=pathlib.Path(__file__).resolve().parents[1];b=[sys.executable,'-B','-m','glimmer_core','quality-jobs','--store',str(self.path)];p=subprocess.run(b+['start','--id',self.id,'--approve',self.a,'--confirm-execution'],input=json.dumps(self.r),text=True,capture_output=True,cwd=cwd);self.assertEqual(p.returncode,3,p.stderr);self.assertEqual(json.loads(p.stdout)['status'],'unconfirmed');p=subprocess.run(b+['result','--id',self.id],capture_output=True,cwd=cwd);self.assertEqual(p.returncode,2);r=json.loads(subprocess.check_output(b+['status','--id',self.id],text=True,cwd=cwd));self.assertEqual(r['status'],'unconfirmed')
if __name__=='__main__':unittest.main()
