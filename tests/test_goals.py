import concurrent.futures
import json
import os
import pathlib
import tempfile
import unittest
import uuid
from unittest.mock import patch
from glimmer_core import goals, secure_files

def oid():return uuid.uuid4().hex

class Goals(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=pathlib.Path(self.temp.name)/"goals"
        self.store=goals.GoalStore(self.path)
        self.store.initialize()
    def tearDown(self):
        self.temp.cleanup()
    def apply(self,action,args,operation=None,revision=None):
        return self.store.apply(action,args,operation or oid(),self.store.get()["revision"] if revision is None else revision)
    def create(self):
        return self.apply("create",{"objective":"Fictional objective","seconds":120})["goal"]
    def test_create_resume_pause_reopen(self):
        g=self.create()
        self.assertEqual(self.store.get()["active"]["status"],"paused")
        self.apply("resume",{"goal":g})
        self.apply("checkpoint",{"goal":g,"elapsed":20,"note":"Fictional progress"})
        self.apply("pause",{"goal":g})
        state=goals.GoalStore(self.path).get()
        self.assertEqual(state["active"]["remaining"],100)
        self.assertEqual(state["active"]["status"],"paused")
        self.assertEqual(len(state["active"]["checkpoints"]),1)
        self.assertEqual(os.stat(self.path).st_mode&0o777,0o700)
        self.assertEqual(os.stat(self.path/goals.FILE).st_mode&0o777,0o600)
        self.apply("resume",{"goal":g})
        self.assertEqual(self.store.get()["active"]["remaining"],100)

    def test_fifo_and_explicit_next(self):
        g=self.create()
        one=self.apply("enqueue",{"objective":"fictional first","seconds":60})["goal"]
        two=self.apply("enqueue",{"objective":"fictional second","seconds":90})["goal"]
        self.assertEqual([x["id"] for x in self.store.get()["queue"]],[one,two])
        with self.assertRaises(ValueError):self.apply("next",{})
        self.apply("complete",{"goal":g})
        self.assertEqual(self.apply("next",{})["goal"],one)
        state=self.store.get()
        self.assertEqual(state["active"]["status"],"paused")
        self.assertEqual(state["archive"][0]["id"],g)
        self.assertEqual(state["queue"][0]["id"],two)

    def test_explicit_replacement_preserves_old_progress(self):
        g=self.create()
        self.apply("resume",{"goal":g})
        self.apply("checkpoint",{"goal":g,"elapsed":15,"note":"Synthetic progress"})
        queued=self.apply("enqueue",{"objective":"Fictional queue","seconds":60})["goal"]
        with self.assertRaises(ValueError):self.apply("replace",{"goal":oid(),"objective":"Fictional","seconds":90})
        new=self.apply("replace",{"goal":g,"objective":"Fictional replacement","seconds":90})["goal"]
        s=self.store.get()
        self.assertNotEqual(new,g)
        self.assertEqual(s["archive"][0]["status"],"replaced")
        self.assertEqual(s["archive"][0]["remaining"],105)
        self.assertEqual(len(s["archive"][0]["checkpoints"]),1)
        self.assertEqual(s["queue"][0]["id"],queued)
        self.assertEqual(s["active"]["status"],"paused")
        with self.assertRaises(ValueError):self.apply("resume",{"goal":g})

    def test_elapsed_is_terminal(self):
        g=self.create()
        self.apply("resume",{"goal":g})
        with self.assertRaises(ValueError):self.apply("checkpoint",{"goal":g,"elapsed":121,"note":"fiction"})
        self.apply("checkpoint",{"goal":g,"elapsed":120,"note":"fiction"})
        self.assertEqual(self.store.get()["active"]["status"],"elapsed")
        with self.assertRaises(ValueError):self.apply("resume",{"goal":g})
        with self.assertRaises(ValueError):self.apply("complete",{"goal":g})

    def test_drop_queue_archives(self):
        g=self.apply("enqueue",{"objective":"fiction","seconds":60})["goal"]
        self.apply("drop-queued",{"goal":g})
        self.assertFalse(self.store.get()["queue"])
        self.assertEqual(self.store.get()["archive"][0]["status"],"cancelled")

    def test_duplicate_operation(self):
        operation=oid();args={"objective":"fiction","seconds":60}
        first=self.apply("create",args,operation,0)
        second=self.apply("create",args,operation,0)
        self.assertEqual(first["goal"],second["goal"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(self.store.get()["revision"],1)
        with self.assertRaises(ValueError):self.apply("create",dict(args,seconds=61),operation,0)

    def test_duplicate_checkpoint_no_consumption(self):
        g=self.create();self.apply("resume",{"goal":g})
        op=oid();args={"goal":g,"elapsed":20,"note":"fiction"}
        self.apply("checkpoint",args,op,2)
        self.apply("checkpoint",args,op,2)
        self.assertEqual(self.store.get()["active"]["remaining"],100)
        self.assertEqual(len(self.store.get()["active"]["checkpoints"]),1)

    def test_concurrent_distinct_operations(self):
        def worker(n):
            try:
                self.apply("enqueue",{"objective":f"fiction {n}","seconds":60},oid(),0)
                return True
            except ValueError:return False
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(worker,range(4))),1)
        self.assertEqual(len(self.store.get()["queue"]),1)

    def test_concurrent_identical_operation(self):
        op=oid()
        def worker(_):
            return self.apply("enqueue",{"objective":"fiction","seconds":60},op,0)
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            rows=list(pool.map(worker,range(4)))
        self.assertEqual(sum(not x["duplicate"] for x in rows),1)
        self.assertEqual(len({x["goal"] for x in rows}),1)

    def test_interruption_before_publish(self):
        g=self.create();args={"goal":g}
        op=oid()
        with patch.object(secure_files,"replace",side_effect=OSError("simulated interruption")):
            with self.assertRaises(OSError):self.apply("resume",args,op,1)
        self.assertEqual(goals.GoalStore(self.path).get()["active"]["status"],"paused")
        self.assertFalse(self.apply("resume",args,op,1)["duplicate"])

    def test_interruption_after_publish_retry_does_not_repeat(self):
        g=self.create();args={"goal":g};op=oid()
        original=secure_files.replace
        def interrupted(*a,**kw):
            original(*a,**kw)
            raise OSError("simulated lost response")
        with patch.object(secure_files,"replace",side_effect=interrupted):
            with self.assertRaises(OSError):self.apply("resume",args,op,1)
        self.assertEqual(goals.GoalStore(self.path).get()["active"]["status"],"running")
        self.assertTrue(self.apply("resume",args,op,1)["duplicate"])

    def test_process_exit_before_and_after_publish(self):
        g=self.create();args={"goal":g};op=oid()
        original=secure_files.replace
        for after in (False,True):
            pid=os.fork()
            if pid==0:
                def crash(*a,**kw):
                    if after:original(*a,**kw)
                    os._exit(77)
                try:
                    with patch.object(secure_files,"replace",side_effect=crash):
                        goals.GoalStore(self.path).apply("resume",args,op,1)
                finally:os._exit(78)
            _,status=os.waitpid(pid,0)
            self.assertEqual(os.waitstatus_to_exitcode(status),77)
            state=goals.GoalStore(self.path).get()
            self.assertEqual(state["active"]["status"],"running" if after else "paused")
        self.assertTrue(self.apply("resume",args,op,1)["duplicate"])
        self.assertEqual(self.store.get()["revision"],2)

    def test_corruption_fails_closed(self):
        self.create()
        file=self.path/goals.FILE
        original=file.read_bytes()
        for bad in (b"not-json",b'{"format":1,"format":1}',original.replace(b'"remaining":120',b'"remaining":119')):
            file.write_bytes(bad)
            with self.assertRaises(ValueError):self.store.get()
            with self.assertRaises(ValueError):self.store.apply("enqueue",{"objective":"fiction","seconds":60},oid(),1)
            self.assertEqual(file.read_bytes(),bad)
        file.write_bytes(original)
        self.assertEqual(self.store.get()["revision"],1)

    def test_no_symlinks(self):
        data=self.path/goals.FILE;target=self.path.parent/"private-target"
        data.rename(target);data.symlink_to(target)
        with self.assertRaises(OSError):self.store.get()
        self.assertEqual(json.loads(target.read_text())["revision"],0)

    def test_limits_fail_without_mutation(self):
        self.create()
        with patch.object(goals,"MAX_OPS",1):
            with self.assertRaises(ValueError):self.apply("enqueue",{"objective":"fiction","seconds":60})
        with patch.object(goals,"MAX_QUEUE",0):
            with self.assertRaises(ValueError):self.apply("enqueue",{"objective":"fiction","seconds":60})
        with patch.object(goals,"MAX_GOALS",1):
            with self.assertRaises(ValueError):self.apply("enqueue",{"objective":"fiction","seconds":60})
        self.assertEqual(self.store.get()["revision"],1)
    def test_illegal_states(self):
        g=self.create()
        for action,args in (("pause",{"goal":g}),("checkpoint",{"goal":g,"elapsed":20,"note":"fiction"}),("create",{"objective":"fiction","seconds":60}),("resume",{"goal":g,"extra":True})):
            with self.assertRaises(ValueError):self.apply(action,args)
        self.apply("cancel",{"goal":g})
        with self.assertRaises(ValueError):self.apply("resume",{"goal":g})

if __name__=="__main__":unittest.main()
