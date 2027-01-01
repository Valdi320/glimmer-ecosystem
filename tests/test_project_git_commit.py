import hashlib,json,os,pathlib,subprocess,tempfile,unittest
from glimmer_core import git_commit_worker as w,project_git_commit as c
ACTOR={'name':'Fixture','email':'fixture@example.invalid','message':'Reviewed staged content','timestamp':1798770000}
class Base(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.p=pathlib.Path(self.t.name)/'repo';self.p.mkdir();self.git('init','--initial-branch=main','--template=');self.f=self.p/'a.txt';self.f.write_text('base\n');self.git('add','a.txt');self.git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-m','base');self.initial=self.git('rev-parse','HEAD');self.f.write_text('staged\n');self.git('add','a.txt');self.f.write_text('unstaged\n');self.identity=[w.identity(self.p.stat()),w.identity((self.p/'.git').stat())]
 def git(self,*a):return subprocess.check_output(['git','-C',str(self.p),'-c','core.hooksPath=/dev/null',*a],text=True,stderr=subprocess.STDOUT,env=dict(os.environ,GIT_CONFIG_GLOBAL='/dev/null',GIT_CONFIG_NOSYSTEM='1')).strip()
 def before(self):return {str(x.relative_to(self.p)):hashlib.sha256(x.read_bytes()).hexdigest() for x in self.p.rglob('*') if x.is_file() and not x.is_symlink()}
 def snapshot(self):return w.snapshot(self.p,self.identity,ACTOR)[0]
class Fixture(Base):
 def test_exact_staged_preview_no_mutation(self):
  before=self.before();r=self.snapshot();self.assertEqual(r['parent'],self.initial);self.assertEqual(r['changes'][0]['after']['text'],'staged\n');self.assertEqual(self.f.read_text(),'unstaged\n');self.assertEqual(before,self.before());self.assertEqual(r,self.snapshot())
 def test_exact_tree_listing_matches_review(self):
  b=self.p/'b.txt';b.write_text('addition\n');self.git('add','b.txt');r=self.snapshot();self.assertEqual([x['path'] for x in r['changes']],['a.txt','b.txt'])
 def test_intent_to_add_not_silently_committed(self):
  b=self.p/'later.txt';b.write_text('not yet staged\n');self.git('add','-N','later.txt');r=self.snapshot();self.assertEqual([x['path'] for x in r['changes']],['a.txt'])
 def test_changed_index_changes_approval(self):
  r=self.snapshot();self.git('add','a.txt');self.assertNotEqual(w.digest(r),w.digest(self.snapshot()))
 def test_added_deleted_mode(self):
  self.git('rm','-f','a.txt');b=self.p/'b.txt';b.write_text('new\n');b.chmod(0o755);self.git('add','b.txt');r=self.snapshot();self.assertEqual([(x['path'],x['kind']) for x in r['changes']],[('a.txt','D'),('b.txt','A')]);self.assertEqual(r['changes'][1]['after']['mode'],'100755')
 def test_config_filter_refused(self):
  self.git('config','filter.bad.clean','touch /tmp/never-run');before=self.before()
  with self.assertRaises(ValueError):self.snapshot()
  self.assertEqual(self.before(),before)
 def test_linked_git_metadata_refused(self):
  other=pathlib.Path(self.t.name)/'other';other.write_bytes(b'outside');p=self.p/'.git'/'custom';p.symlink_to(other)
  with self.assertRaises(ValueError):self.snapshot()
  p.unlink();os.link(other,p)
  with self.assertRaises(ValueError):self.snapshot()
  self.assertEqual(other.read_bytes(),b'outside')
 def test_lock_refused(self):
  (self.p/'.git/index.lock').touch()
  with self.assertRaises(ValueError):self.snapshot()
 def test_detached_refused(self):
  self.git('checkout','--detach');
  with self.assertRaises(ValueError):self.snapshot()
 def test_no_staged_changes(self):
  self.git('reset','HEAD','--','a.txt')
  with self.assertRaises(ValueError):self.snapshot()
 def test_legacy_apply_without_sandbox_refused(self):
  before=self.before();r=self.snapshot()
  with self.assertRaises(ValueError):w.apply(self.p,self.identity,ACTOR,w.digest(r),netns='other',pidns='other')
  self.assertEqual(self.before(),before)
 def test_outer_secret_refused(self):
  self.f.write_text('api_key = "a-secret-value-example"\n');self.git('add','a.txt');r=self.snapshot();v={'review':r,'approval':w.digest(r),'status':'review_ready','worktree_readonly':True,'remote_action':False,'model_disclosure':False}
  with self.assertRaises(ValueError):c.checked_review(v,self.identity,ACTOR)
 def test_outer_binary_and_sensitive_paths(self):
  p=self.p/'credentials.txt';p.write_text('fixture\n');self.git('add','credentials.txt');r=self.snapshot();v={'review':r,'approval':w.digest(r),'status':'review_ready','worktree_readonly':True,'remote_action':False,'model_disclosure':False}
  with self.assertRaises(ValueError):c.checked_review(v,self.identity,ACTOR)
 def test_metadata_approval_mismatch(self):
  r=self.snapshot();v={'review':r,'approval':'0'*64,'status':'review_ready','worktree_readonly':True,'remote_action':False,'model_disclosure':False}
  with self.assertRaises(ValueError):c.checked_review(v,self.identity,ACTOR)
class Real(Base):
 @classmethod
 def setUpClass(cls):
  if os.environ.get('GLIMMER_PROJECT_GIT_REAL')!='1':raise unittest.SkipTest('Explicit real Git sandbox integration')
 def test_real_exact_commit_staged_only(self):
  before=self.before();r=c.execute(str(self.p),ACTOR,confirm=True);self.assertEqual(self.before(),before);x=c.execute(str(self.p),ACTOR,approval=r['approval'],confirm=True);self.assertEqual(x['status'],'committed');self.assertEqual(self.git('show','HEAD:a.txt'),'staged');self.assertEqual(self.f.read_text(),'unstaged\n');self.assertEqual(before['.git/index'],self.before()['.git/index']);self.assertEqual(self.git('rev-parse','HEAD^'),self.initial);self.assertEqual(self.git('log','-1','--format=%s'),ACTOR['message'])
 def test_real_stale_refused(self):
  r=c.execute(str(self.p),ACTOR,confirm=True);self.git('add','a.txt');before=self.before()
  with self.assertRaises(ValueError):c.execute(str(self.p),ACTOR,approval=r['approval'],confirm=True)
  self.assertEqual(before,self.before())
 def test_real_multiple_staged_paths_and_unstaged(self):
  b=self.p/'b.txt';b.write_text('addition\n');self.git('add','b.txt');u=self.p/'untracked.txt';u.write_text('untracked\n');before=self.before();r=c.execute(str(self.p),ACTOR,confirm=True);self.assertEqual([x['path'] for x in r['review']['changes']],['a.txt','b.txt']);x=c.execute(str(self.p),ACTOR,approval=r['approval'],confirm=True);self.assertEqual(x['status'],'committed');self.assertEqual(self.git('show','HEAD:b.txt'),'addition');self.assertEqual(u.read_text(),'untracked\n');self.assertEqual(self.f.read_text(),'unstaged\n');self.assertEqual(before['.git/index'],self.before()['.git/index'])
 def test_real_lock_and_hostile_config_refuse(self):
  r=c.execute(str(self.p),ACTOR,confirm=True);lock=self.p/'.git/index.lock';lock.touch();before=self.before()
  with self.assertRaises(ValueError):c.execute(str(self.p),ACTOR,approval=r['approval'],confirm=True)
  self.assertEqual(self.before(),before);lock.unlink();self.git('config','filter.bad.clean','touch /tmp/never-run');before=self.before()
  with self.assertRaises(ValueError):c.execute(str(self.p),ACTOR,approval=r['approval'],confirm=True)
  self.assertEqual(self.before(),before)
if __name__=='__main__':unittest.main()
