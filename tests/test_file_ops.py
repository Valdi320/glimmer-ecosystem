import pathlib,tempfile,unittest,os,stat,threading
from unittest.mock import patch
from glimmer_core import file_ops as f
class FileOps(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='file-ops-fixture-');self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.src=self.root/'source';self.dst=self.root/'destination';self.src.mkdir();self.dst.mkdir()
        self.p=self.src/'sample.txt';self.p.write_text('fictional file\n');self.p.chmod(0o644)
        self.req={'action':'copy','source_root':str(self.src),'source':'sample.txt','destination_root':str(self.dst),'destination':'sample-copy.txt'}
    def run_op(self,req=None):
        req=self.req if req is None else req;return f.apply(req,f.preview(req)['approval'],confirm=True)
    def test_preview_inert(self):
        p=f.preview(self.req);self.assertFalse(p['execution_performed']);self.assertFalse((self.dst/'sample-copy.txt').exists());self.assertEqual(self.p.read_text(),'fictional file\n')
    def test_copy(self):
        r=self.run_op();dest=self.dst/'sample-copy.txt';self.assertEqual(r['status'],'copied');self.assertEqual(dest.read_bytes(),self.p.read_bytes());self.assertEqual(stat.S_IMODE(dest.stat().st_mode),0o600);self.assertTrue(self.p.exists())
    def test_copy_binary_content(self):
        self.p.write_bytes(b'\x00\x01\xff');self.run_op();self.assertEqual((self.dst/'sample-copy.txt').read_bytes(),b'\x00\x01\xff')
    def test_confirmation(self):
        with self.assertRaises(ValueError):f.apply(self.req,f.preview(self.req)['approval'])
    def test_no_overwrite(self):
        old=f.preview(self.req)['approval'];dest=self.dst/'sample-copy.txt';dest.write_text('protected')
        with self.assertRaises(FileExistsError):f.apply(self.req,old,confirm=True)
        self.assertEqual(dest.read_text(),'protected');self.assertTrue(self.p.exists())
    def test_changed_source(self):
        p=f.preview(self.req);self.p.write_text('changed')
        with self.assertRaises(ValueError):f.apply(self.req,p['approval'],confirm=True)
        self.assertFalse((self.dst/'sample-copy.txt').exists())
    def test_parent_replaced(self):
        p=f.preview(self.req);self.dst.rename(self.root/'old');self.dst.mkdir()
        with self.assertRaises(ValueError):f.apply(self.req,p['approval'],confirm=True)
        self.assertFalse((self.dst/'sample-copy.txt').exists())
    def test_sensitive_and_paths(self):
        for path in ('../outside.txt','api-key.txt','.secret','/etc/passwd'):
            with self.subTest(path=path),self.assertRaises(ValueError):f.preview(self.req|{'source':path})
        self.p.write_text('password: synthetic-fixture-value')
        with self.assertRaises(ValueError):f.preview(self.req)
    def test_hardlink(self):
        os.link(self.p,self.src/'hard.txt')
        with self.assertRaises(ValueError):f.preview(self.req)
    def test_symlink(self):
        self.p.unlink();self.p.symlink_to('/etc/passwd')
        with self.assertRaises(OSError):f.preview(self.req)
    def test_move_refused_without_mutation(self):
        req=self.req|{'action':'move'}
        with self.assertRaises(ValueError):f.preview(req)
        with self.assertRaises(ValueError):f.apply(req,'0'*64,confirm=True)
        self.assertTrue(self.p.exists());self.assertFalse((self.dst/'sample-copy.txt').exists())
    def test_source_swap_at_publication_copies_exact_reviewed_bytes(self):
        publish=f.publish_open_file
        def swap(fd,df,name):
            self.p.rename(self.src/'original.txt');self.p.write_text('unapproved replacement');return publish(fd,df,name)
        with patch.object(f,'publish_open_file',side_effect=swap):r=self.run_op()
        self.assertEqual(r['status'],'copied');self.assertEqual((self.dst/'sample-copy.txt').read_text(),'fictional file\n');self.assertEqual(self.p.read_text(),'unapproved replacement');self.assertEqual((self.src/'original.txt').read_text(),'fictional file\n')
    def test_mkdir(self):
        req={'action':'mkdir','destination_root':str(self.dst),'destination':'new-dir'};r=self.run_op(req)
        self.assertEqual(r['status'],'directory_created');self.assertEqual(stat.S_IMODE((self.dst/'new-dir').stat().st_mode),0o700)
        with self.assertRaises(FileExistsError):f.preview(req)
    def test_race_no_overwrite(self):
        approval=f.preview(self.req)['approval'];barrier=threading.Barrier(2);results=[]
        def worker():
            barrier.wait()
            try:r=f.apply(self.req,approval,confirm=True);results.append(r['status'])
            except (OSError,ValueError):results.append('refused')
        threads=[threading.Thread(target=worker) for _ in range(2)]
        for t in threads:t.start()
        for t in threads:t.join(5);self.assertFalse(t.is_alive())
        self.assertEqual(sorted(results),['copied','refused']);self.assertEqual((self.dst/'sample-copy.txt').read_bytes(),self.p.read_bytes())
    def test_destination_created_at_publication_preserved(self):
        publish=f.publish_open_file;dest=self.dst/'sample-copy.txt'
        def race(fd,df,name):
            dest.write_text('protected');return publish(fd,df,name)
        with patch.object(f,'publish_open_file',side_effect=race),self.assertRaises(FileExistsError):self.run_op()
        self.assertEqual(dest.read_text(),'protected');self.assertTrue(self.p.exists());self.assertEqual([x.name for x in self.dst.iterdir()],['sample-copy.txt'])
    def test_no_named_staging_even_on_failure(self):
        def fail(fd,df,name):
            self.assertEqual(list(self.dst.iterdir()),[]);self.assertEqual(os.fstat(fd).st_nlink,0);raise OSError('synthetic failure')
        with patch.object(f,'publish_open_file',side_effect=fail),self.assertRaises(OSError):self.run_op()
        self.assertEqual(list(self.dst.iterdir()),[]);self.assertTrue(self.p.exists())
    def test_cross_filesystem_copy_and_move_refusal(self):
        configured=os.environ.get("GLIMMER_FILE_OPS_CROSS_ROOT")
        base=pathlib.Path(configured) if configured else pathlib.Path(__file__).parent
        if not configured:
            try:f.caps.root_path(str(base))
            except ValueError:self.skipTest("Select a dedicated non-system filesystem with GLIMMER_FILE_OPS_CROSS_ROOT")
        if base.stat().st_dev==self.dst.stat().st_dev:self.skipTest("No second filesystem available")
        with tempfile.TemporaryDirectory(prefix="fileops-cross-",dir=base) as raw:
            destination=pathlib.Path(raw)
            request=self.req|{"destination_root":str(destination)}
            with self.assertRaises(ValueError):f.preview(request|{"action":"move"})
            result=self.run_op(request);self.assertEqual(result["status"],"copied")
            self.assertEqual((destination/"sample-copy.txt").read_bytes(),self.p.read_bytes())
            self.assertTrue(self.p.exists())
