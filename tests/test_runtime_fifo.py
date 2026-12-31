import argparse,json,multiprocessing as mp,os,pathlib,subprocess,sys,tempfile,time,unittest
from unittest import mock
from glimmer_core import runtime_fifo as f,runtime as rt

def hold(d,conn,release):
    try:
        with f.Queue(d) as q:
            with q.lease(8) as ticket:
                conn.send(("active",ticket.number));release.wait(8)
        conn.send(("done",None))
    except BaseException as e:conn.send(("error",str(e)))

def acquire_only(d,conn):
    with f.Queue(d) as q:
        with q.lease(8) as ticket:
            conn.send(ticket.number);time.sleep(30)

def eventually(fn,seconds=4):
    stop=time.monotonic()+seconds
    while time.monotonic()<stop:
        v=fn()
        if v:return v
        time.sleep(.025)
    raise AssertionError("Condition not observed in time.")

class RuntimeFIFO(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.d=pathlib.Path(self.temp.name)
        self.ctx=mp.get_context("fork")
    def child(self,target,*args):
        p=self.ctx.Process(target=target,args=args);p.start()
        self.addCleanup(self.stop,p);return p
    def stop(self,p):
        if p.is_alive():p.terminate()
        p.join(3)
    def status(self):
        with f.Queue(self.d) as q:return q.status()
    def test_ticket_monotonic_and_empty(self):
        with f.Queue(self.d) as q:
            with q.lease(2) as t:self.assertEqual(t.number,1)
            with q.lease(2) as t:self.assertEqual(t.number,2)
            self.assertEqual(q.status(),{"next":3,"jobs":[]})
    def test_two_processes_fifo_order(self):
        a,b=self.ctx.Pipe(False);e1=self.ctx.Event();p1=self.child(hold,self.d,b,e1)
        self.assertTrue(a.poll(3));self.assertEqual(a.recv(),("active",1))
        c,d=self.ctx.Pipe(False);e2=self.ctx.Event();p2=self.child(hold,self.d,d,e2)
        eventually(lambda:len(self.status()["jobs"])==2)
        x,y=self.ctx.Pipe(False);e3=self.ctx.Event();p3=self.child(hold,self.d,y,e3)
        eventually(lambda:len(self.status()["jobs"])==3)
        self.assertFalse(c.poll(.1));self.assertFalse(x.poll(.1))
        e1.set();self.assertTrue(c.poll(3));self.assertEqual(c.recv(),("active",2));self.assertFalse(x.poll(.1))
        e2.set();self.assertTrue(x.poll(3));self.assertEqual(x.recv(),("active",3))
        e3.set()
        for p in (p1,p2,p3):p.join(3);self.assertEqual(p.exitcode,0)
        self.assertEqual(self.status()["jobs"],[])
    def test_dead_waiter_pruned_but_active_remains(self):
        a,b=self.ctx.Pipe(False);ev=self.ctx.Event();p1=self.child(hold,self.d,b,ev)
        self.assertTrue(a.poll(3));self.assertEqual(a.recv(),("active",1))
        c,d=self.ctx.Pipe(False);p2=self.child(acquire_only,self.d,d)
        eventually(lambda:len(self.status()["jobs"])==2);self.stop(p2)
        with f.Queue(self.d) as q:
            n=q.enqueue();self.assertEqual(n,3)
            self.assertEqual([x["ticket"] for x in q.status()["jobs"]],[1,3])
            self.assertFalse(q.admission(n));q.finish(n,False)
        ev.set();p1.join(3);self.assertEqual(p1.exitcode,0)
    def test_dead_active_fails_closed(self):
        a,b=self.ctx.Pipe(False);p=self.child(acquire_only,self.d,b)
        self.assertTrue(a.poll(3));self.assertEqual(a.recv(),1);self.stop(p)
        with f.Queue(self.d) as q:
            self.assertEqual(q.status()["jobs"],[{"ticket":1,"state":"active","owner_alive":False}])
            with self.assertRaises(RuntimeError):
                with q.lease(1):self.fail("Orphan must block grants.")
            self.assertEqual([j["ticket"] for j in q.status()["jobs"]],[1])
    def test_cancel_before_grant(self):
        with f.Queue(self.d) as q:
            with self.assertRaises(RuntimeError):
                with q.lease(1,lambda:True):self.fail("Cancelled ticket granted.")
            self.assertEqual(q.status()["jobs"],[])
    def test_explicit_retain_blocks_subsequent_lease(self):
        with f.Queue(self.d) as q:
            with q.lease(2) as t:t.retain()
            self.assertEqual(q.status()["jobs"][0]["state"],"active")
            with self.assertRaises(RuntimeError):q.enqueue()
    def test_pid_reuse_waiter_only(self):
        data={"jobs":[{"pid":77,"start":"1","state":"waiting"},{"pid":78,"start":"1","state":"active"}]}
        with mock.patch.object(f,"process_start",return_value="2"):f.prune_waiters(data)
        self.assertEqual(len(data["jobs"]),1);self.assertEqual(data["jobs"][0]["state"],"active")
    def test_corrupt_state_and_duplicate_key_fail_closed(self):
        with f.Queue(self.d) as q:
            n=q.enqueue();q.finish(n,False)
            (self.d/f.STATE).write_text('{"version":1,"version":1}')
            with self.assertRaises(ValueError):q.enqueue()
        self.assertEqual((self.d/f.STATE).read_text(),'{"version":1,"version":1}')
    def test_scope_and_lock_replacement_refused(self):
        with f.Queue(self.d) as q:
            n=q.enqueue();q.finish(n,False)
            p=self.d/f.STATE;data=json.loads(p.read_text());data["scope"]["boot"]="different"
            p.write_text(json.dumps(data))
            with self.assertRaises(ValueError):q.enqueue()
        (self.d/f.LOCK).unlink()
        with f.Queue(self.d) as q:
            with self.assertRaises(ValueError):q.enqueue()
    def test_symlink_or_public_queue_refused(self):
        with tempfile.TemporaryDirectory() as b:
            link=pathlib.Path(b)/"link";link.symlink_to(self.d,target_is_directory=True)
            with self.assertRaises(OSError):
                with f.Queue(link):pass
        self.d.chmod(0o755)
        with self.assertRaises(ValueError):
            with f.Queue(self.d):pass
    def test_queue_status_cli(self):
        with f.Queue(self.d) as q:
            n=q.enqueue();q.finish(n,False)
        r=subprocess.run([sys.executable,"-B","-m","glimmer_core.runtime","queue-status","--queue-dir",str(self.d)],capture_output=True,text=True,timeout=5)
        self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout),{"next":2,"jobs":[]})
    def runtime_args(self):
        state=self.d/"engine-state";state.mkdir(mode=0o700)
        queue=self.d/"shared-queue";queue.mkdir(mode=0o700)
        engine=self.d/"llama-server";engine.write_text("#!/bin/sh\nexit 0\n");engine.chmod(0o700)
        model=self.d/"fixture.gguf";model.write_bytes(b"fixture")
        key=self.d/"key";key.write_text("synthetic-key-for-runtime-fixture\n");key.chmod(0o600)
        return argparse.Namespace(backend="cpu",min_vram_mib=0,min_ram_mib=8192,seconds=10,index=0,
            block_process=[],engine=str(engine),model=str(model),draft=None,key_file=str(key),state_dir=str(state),
            library_dir=[],port=18178,alias="fixture",context=2048,profile="standard",queue_dir=str(queue),queue_wait=2)
    def test_runtime_preflight_refusal_releases_ticket(self):
        args=self.runtime_args()
        with mock.patch.object(rt,"read_sample",return_value=rt.Sample(1024,0)),mock.patch.object(rt.time,"sleep"):
            with self.assertRaises(RuntimeError):rt.run(args)
        with f.Queue(args.queue_dir) as q:self.assertEqual(q.status()["jobs"],[])
    def test_runtime_retains_lease_if_child_still_alive(self):
        args=self.runtime_args()
        with mock.patch.object(rt,"read_sample",return_value=rt.Sample(16*1024*1024,0)),mock.patch.object(rt.time,"sleep"),mock.patch.object(rt.socket,"socket"),mock.patch.object(rt.subprocess,"Popen") as start,mock.patch.object(rt,"supervise",side_effect=RuntimeError("fixture")):
            start.return_value.poll.return_value=None
            with self.assertRaises(RuntimeError):rt.run(args)
        with f.Queue(args.queue_dir) as q:self.assertEqual(q.status()["jobs"][0]["state"],"active")
    def test_missing_state_not_reinitialized(self):
        with f.Queue(self.d) as q:
            n=q.enqueue();q.finish(n,False)
            (self.d/f.STATE).unlink()
            with self.assertRaises(FileNotFoundError):q.enqueue()
        self.assertFalse((self.d/f.STATE).exists())

if __name__=="__main__":unittest.main()
