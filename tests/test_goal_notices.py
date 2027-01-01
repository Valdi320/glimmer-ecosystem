import concurrent.futures,hashlib,json,os,pathlib,tempfile,unittest,uuid,subprocess,sys
from glimmer_core import goals,goal_notices as notices,goal_worker
def uid():return uuid.uuid4().hex
class InboxTest(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.path=pathlib.Path(self.t.name)/'store';self.s=goals.GoalStore(self.path);self.s.initialize();self.box=notices.Inbox(self.path)
 def tearDown(self):self.t.cleanup()
 def apply(self,action,args,operation=None):return self.s.apply(action,args,operation or uid(),self.s.get()['revision'])['goal']
 def create(self,seconds=120):return self.apply('create',{'objective':'PRIVATE_FIXTURE_DO_NOT_SHOW','seconds':seconds})
 def pending(self):return self.box.pending()['pending']
 def complete(self):
  g=self.create();self.apply('complete',{'goal':g});return g
 def start_attempt(self,g,seconds=20):
  self.apply('resume',{'goal':g});a=uid();self.apply('reserve-attempt',{'goal':g,'seconds':seconds},a);return a
 def finish(self,a):
  self.apply('record-attempt',{'attempt':a,'result':'PRIVATE_RESULT_DO_NOT_SHOW'});self.apply('finalize-attempt',{'attempt':a})
 def test_no_notice_on_running_paused_queue(self):
  g=self.create();self.apply('resume',{'goal':g});self.apply('enqueue',{'objective':'x','seconds':60});self.assertEqual(self.pending(),[]);self.assertFalse((self.path/notices.FILE).exists())
 def test_completed_and_ack_reopen(self):
  g=self.complete();e=self.pending()[0];self.assertEqual((e['goal'],e['status']),(g,'completed'));self.assertNotIn('PRIVATE',json.dumps(e));self.assertEqual(self.box.acknowledge(e['id'],confirm=True)['status'],'acknowledged');self.assertEqual(notices.Inbox(self.path).pending()['pending'],[]);self.assertEqual(self.box.acknowledge(e['id'],confirm=True)['status'],'already_acknowledged')
 def test_exact_confirmation_and_unknown(self):
  self.complete();e=self.pending()[0];
  for i,confirm in [(e['id'],False),('f'*64,True),([],True)]:
   with self.assertRaises(ValueError):self.box.acknowledge(i,confirm=confirm)
  self.assertEqual(len(self.pending()),1)
 def test_archive_preserves_ids(self):
  g=self.complete();e=self.pending()[0];self.box.acknowledge(e['id'],confirm=True);self.apply('enqueue',{'objective':'next','seconds':60});self.apply('next',{});self.assertEqual(self.pending(),[]);self.assertEqual(self.box.pending()['acknowledged_count'],1)
 def test_cancelled_and_replaced(self):
  g=self.create();self.apply('replace',{'goal':g,'objective':'new','seconds':60});ng=self.s.get()['active']['id'];self.apply('cancel',{'goal':ng});self.assertEqual({e['status'] for e in self.pending()},{'replaced','cancelled'})
 def test_elapsed_while_reserved_suppressed_until_final(self):
  g=self.create(60);a=self.start_attempt(g,60);self.assertEqual(self.s.get()['active']['status'],'elapsed');self.assertEqual(self.pending(),[]);self.apply('record-attempt',{'attempt':a,'result':'PRIVATE_RESULT_DO_NOT_SHOW'});self.assertEqual(self.pending(),[]);self.apply('finalize-attempt',{'attempt':a});es=self.pending();self.assertEqual({e['status'] for e in es},{'elapsed','finalized'});self.assertNotIn('PRIVATE',json.dumps(es));self.assertTrue(any(e.get('result_sha256')==hashlib.sha256(b'PRIVATE_RESULT_DO_NOT_SHOW').hexdigest() for e in es))
 def test_abandoned_and_cancelled(self):
  g=self.create();a=self.start_attempt(g);self.apply('cancel',{'goal':g});self.assertEqual(self.pending(),[]);self.apply('abandon-attempt',{'attempt':a});self.assertEqual({e['status'] for e in self.pending()},{'abandoned','cancelled'})
 def test_attempt_ack_is_not_goal_completion(self):
  g=self.create();a=self.start_attempt(g);self.finish(a);e=self.pending()[0];self.assertEqual(e['kind'],'attempt');self.box.acknowledge(e['id'],confirm=True);self.assertEqual(self.s.get()['active']['status'],'running');self.apply('complete',{'goal':g});self.assertEqual([e['kind'] for e in self.pending()],['goal'])
 def test_race_ack_same_id_and_source_unchanged(self):
  self.complete();e=self.pending()[0];before=(self.path/goals.FILE).read_bytes()
  with concurrent.futures.ThreadPoolExecutor(4) as ex:rows=list(ex.map(lambda _:notices.Inbox(self.path).acknowledge(e['id'],confirm=True),range(4)))
  self.assertEqual([r['status'] for r in rows].count('acknowledged'),1);self.assertEqual((self.path/goals.FILE).read_bytes(),before);self.assertEqual(os.stat(self.path/notices.FILE).st_mode&0o777,0o600)
 def test_fault_corrupt_ledger_refused(self):
  self.complete();p=self.path/notices.FILE;p.write_text('{');p.chmod(0o600)
  with self.assertRaises(ValueError):self.pending()
  self.assertEqual(p.read_text(),'{')
 def test_symlink_and_hardlink_refused(self):
  self.complete();p=self.path/notices.FILE;other=pathlib.Path(self.t.name)/'other';other.write_text('{}');other.chmod(0o600);p.symlink_to(other)
  with self.assertRaises((ValueError,OSError)):self.pending()
  p.unlink();os.link(other,p)
  with self.assertRaises((ValueError,OSError)):self.pending()
  self.assertEqual(other.read_text(),'{}')
 def test_ack_unknown_state_refused(self):
  self.complete();p=self.path/notices.FILE;p.write_bytes(notices.pack({'a'*64}));p.chmod(0o600)
  with self.assertRaises(ValueError):self.pending()
 def test_failed_write_leaves_unacknowledged(self):
  from unittest.mock import patch
  self.complete();e=self.pending()[0]
  with patch.object(notices.secure_files,'write_new',side_effect=OSError('synthetic fault')):
   with self.assertRaises(OSError):self.box.acknowledge(e['id'],confirm=True)
  self.assertEqual(self.pending()[0]['id'],e['id'])
 def test_real_worker_lifecycle(self):
  g=self.create();self.apply('resume',{'goal':g})
  class FixtureModel:
   calls=0
   def ask(inner,messages,effort=None):
    inner.calls+=1
    self.assertEqual(self.pending(),[])
    return 'Fictional bounded result.'
  model=FixtureModel();op=uid();r,rc=goal_worker.step(model,self.s,g,op,self.s.get()['revision'],10,confirm_local_disclosure=True)
  self.assertEqual(rc,0);self.assertEqual(model.calls,1);self.assertEqual(self.pending()[0]['status'],'finalized');self.assertEqual(self.pending()[0]['attempt'],op);self.assertEqual(self.s.get()['active']['status'],'running')
 def test_cli_end_to_end(self):
  self.complete();cwd=pathlib.Path(__file__).resolve().parents[1]
  base=[sys.executable,'-B','-m','glimmer_core','goal-notices','--store',str(self.path)]
  result=json.loads(subprocess.check_output(base+['pending'],cwd=cwd,text=True));eid=result['pending'][0]['id'];ack=json.loads(subprocess.check_output(base+['ack','--id',eid,'--confirm'],cwd=cwd,text=True));self.assertEqual(ack['status'],'acknowledged');self.assertEqual(json.loads(subprocess.check_output(base+['pending'],cwd=cwd,text=True))['pending'],[])
if __name__=='__main__':unittest.main()
