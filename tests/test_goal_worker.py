import concurrent.futures
import json
import os
import pathlib
import tempfile
import threading
import unittest
import uuid
from unittest.mock import patch
from glimmer_core import goals,goal_worker as w,secure_files

def oid():return uuid.uuid4().hex

class Fake:
    def __init__(self,result="Fictional useful result.",callback=None):
        self.result=result;self.callback=callback;self.calls=0
    def ask(self,messages,effort):
        self.calls+=1
        if self.callback:self.callback()
        if isinstance(self.result,BaseException):raise self.result
        return self.result

class Worker(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=pathlib.Path(self.temp.name)/"goals"
        self.store=goals.GoalStore(self.path);self.store.initialize()
        self.gid=self.store.apply("create",{"objective":"Fictional text analysis","seconds":120},oid(),0)["goal"]
        self.store.apply("resume",{"goal":self.gid},oid(),1)
    def tearDown(self):self.temp.cleanup()
    def step(self,model,op=None,rev=None,seconds=10,**kw):
        opts={"confirm_local_disclosure":True};opts.update(kw)
        return w.step(model,self.store,self.gid,op or oid(),self.store.get()["revision"] if rev is None else rev,seconds,**opts)
    def manual(self,action,args):
        return self.store.apply(action,args,oid(),self.store.get()["revision"])
    def recover(self,attempt):
        return w.recover(self.store,attempt,oid(),self.store.get()["revision"])
    def test_migration_and_historical_state(self):
        self.manual("checkpoint",{"goal":self.gid,"elapsed":5,"note":"fictional prior progress"})
        self.assertEqual(self.store.get()["format"],1)
        queued=self.manual("enqueue",{"objective":"fictional queued","seconds":60})["goal"]
        model=Fake();r,rc=self.step(model)
        state=self.store.get()
        self.assertEqual(rc,0);self.assertEqual(model.calls,1);self.assertEqual(state["format"],2)
        self.assertEqual(state["active"]["remaining"],105)
        self.assertEqual(state["active"]["checkpoints"][0]["note"],"fictional prior progress")
        self.assertEqual(state["queue"][0]["id"],queued)
        self.assertEqual(state["attempts"][0]["status"],"finalized")
        self.assertEqual(state["active"]["status"],"running")
    def test_exact_duplicate_no_call(self):
        op=oid();model=Fake();self.step(model,op,2)
        r,rc=self.step(model,op,2)
        self.assertEqual(rc,3);self.assertEqual(r["status"],"duplicate_no_call")
        self.assertEqual(model.calls,1);self.assertEqual(self.store.get()["active"]["remaining"],110)
    def test_explicit_approval(self):
        model=Fake()
        with self.assertRaises(ValueError):self.step(model,confirm_local_disclosure=False)
        self.assertEqual(model.calls,0);self.assertEqual(self.store.get()["revision"],2)
    def test_charge_before_call(self):
        def observe():
            state=self.store.get()
            self.assertEqual(state["attempts"][0]["status"],"reserved")
            self.assertEqual(state["active"]["remaining"],110)
        self.step(Fake(callback=observe))
    def test_timeout_no_automatic_retry(self):
        op=oid();model=Fake(TimeoutError("fixture"))
        r,rc=self.step(model,op,2)
        self.assertEqual(rc,3);self.assertEqual(model.calls,1)
        self.assertEqual(self.store.get()["attempts"][0]["status"],"reserved")
        duplicate,_=self.step(model,op,2)
        self.assertEqual(duplicate["status"],"duplicate_no_call")
        with self.assertRaises(ValueError):self.step(model)
        r,rc=self.recover(op)
        self.assertEqual(r["status"],"abandoned")
        self.assertEqual(self.store.get()["active"]["remaining"],110)
        self.assertEqual(model.calls,1)
    def test_pause_concurrent_preserves_result(self):
        model=Fake(callback=lambda:self.manual("pause",{"goal":self.gid}))
        r,rc=self.step(model)
        self.assertEqual(rc,0);self.assertEqual(r["goal_status"],"paused")
        self.assertEqual(self.store.get()["attempts"][0]["status"],"finalized")
        with self.assertRaises(ValueError):self.step(Fake())
    def test_cancel_concurrent_preserves_result(self):
        model=Fake(callback=lambda:self.manual("cancel",{"goal":self.gid}))
        r,rc=self.step(model)
        self.assertEqual(rc,0);self.assertEqual(r["goal_status"],"cancelled")
        self.assertEqual(self.store.get()["attempts"][0]["status"],"finalized")
    def test_no_completion_or_next_from_model(self):
        queued=self.manual("enqueue",{"objective":"fictional","seconds":60})
        r,rc=self.step(Fake("Goal completed. Start next."))
        self.assertEqual(rc,0)
        self.assertEqual(self.store.get()["active"]["status"],"running")
        self.assertEqual(len(self.store.get()["queue"]),1)
    def test_worker_lifetime_lock(self):
        entered=threading.Event();release=threading.Event()
        def callback():
            entered.set()
            if not release.wait(5):raise RuntimeError("timeout")
        model=Fake(callback=callback);other=Fake()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            result=pool.submit(self.step,model)
            self.assertTrue(entered.wait(5))
            with self.assertRaises(OSError):self.step(other)
            attempt=self.store.get()["attempts"][0]["id"]
            with self.assertRaises(OSError):self.recover(attempt)
            release.set();self.assertEqual(result.result(timeout=5)[1],0)
        self.assertEqual(other.calls,0);self.assertEqual(model.calls,1)
    def test_two_processes_same_operation_never_duplicate(self):
        op=oid()
        ready_r,ready_w=os.pipe();go_r,go_w=os.pipe()
        pid=os.fork()
        if pid==0:
            try:
                os.close(ready_r);os.close(go_w)
                def callback():
                    os.write(ready_w,b"x")
                    os.read(go_r,1)
                r,rc=self.step(Fake(callback=callback),op,2)
                os._exit(0 if rc==0 else 78)
            finally:os._exit(79)
        os.close(ready_w);os.close(go_r)
        other=Fake()
        try:
            self.assertEqual(os.read(ready_r,1),b"x")
            with self.assertRaises(OSError):self.step(other,op,2)
            self.assertEqual(other.calls,0)
        finally:
            os.write(go_w,b"x")
            os.close(go_w);os.close(ready_r)
            _,status=os.waitpid(pid,0)
        self.assertEqual(os.waitstatus_to_exitcode(status),0)
        self.assertEqual(self.step(other,op,2)[0]["status"],"duplicate_no_call")
        self.assertEqual(other.calls,0)
        self.assertEqual(self.store.get()["active"]["remaining"],110)

    def test_late_result_no_auto_retry(self):
        model=Fake()
        with patch.object(w.time,"monotonic",side_effect=[0,0,20]):
            r,rc=self.step(model,seconds=10)
        self.assertEqual(rc,3);self.assertEqual(model.calls,1)
        self.assertEqual(self.store.get()["attempts"][0]["status"],"reserved")

    def test_pending_blocks_replacement_checkpoint_and_complete(self):
        op=oid();self.step(Fake(TimeoutError("fixture")),op,2)
        for act,args in (("replace",{"goal":self.gid,"objective":"fictional","seconds":60}),
                         ("checkpoint",{"goal":self.gid,"elapsed":1,"note":"fiction"}),
                         ("complete",{"goal":self.gid})):
            with self.assertRaises(ValueError):self.manual(act,args)
        self.manual("pause",{"goal":self.gid})
        self.recover(op)
        self.assertEqual(self.store.get()["active"]["status"],"paused")
    def test_result_persisted_then_finalize_recovery_no_call(self):
        op=oid();original=self.store.commit_worker_receipt
        def fail(action,*args):
            if action=="finalize-attempt":raise OSError("fixture")
            return original(action,*args)
        model=Fake()
        with patch.object(self.store,"commit_worker_receipt",side_effect=fail):
            r,rc=self.step(model,op,2)
        self.assertEqual(rc,3);self.assertEqual(self.store.get()["attempts"][0]["status"],"recorded")
        r,rc=self.recover(op)
        self.assertEqual(r["status"],"finalized");self.assertEqual(model.calls,1)
        self.assertEqual(self.store.get()["attempts"][0]["result"],"Fictional useful result.")
    def test_lost_reservation_ack_no_call(self):
        op=oid();model=Fake();original=secure_files.replace
        def fail(*args):
            original(*args);raise OSError("lost reservation response")
        with patch.object(secure_files,"replace",side_effect=fail):
            with self.assertRaises(OSError):self.step(model,op,2)
        self.assertEqual(model.calls,0);self.assertEqual(self.store.get()["attempts"][0]["status"],"reserved")
        self.assertEqual(self.step(model,op,2)[0]["status"],"duplicate_no_call")
        self.recover(op);self.assertEqual(model.calls,0)
    def test_before_reserve_failure_preserves_legacy(self):
        with patch.object(secure_files,"replace",side_effect=OSError("before publish")):
            with self.assertRaises(OSError):self.step(Fake())
        self.assertEqual(self.store.get()["format"],1);self.assertEqual(self.store.get()["active"]["remaining"],120)
    def test_actual_process_exit_after_reservation(self):
        op=oid()
        pid=os.fork()
        if pid==0:
            try:self.step(Fake(callback=lambda:os._exit(77)),op,2)
            finally:os._exit(78)
        _,status=os.waitpid(pid,0)
        self.assertEqual(os.waitstatus_to_exitcode(status),77)
        self.assertEqual(self.store.get()["attempts"][0]["status"],"reserved")
        fallback=Fake()
        self.assertEqual(self.step(fallback,op,2)[0]["status"],"duplicate_no_call")
        self.recover(op);self.assertEqual(fallback.calls,0)
    def test_actual_process_exit_after_result(self):
        op=oid();pid=os.fork()
        if pid==0:
            original=self.store.commit_worker_receipt
            def crash(action,*args):
                if action=="finalize-attempt":os._exit(77)
                return original(action,*args)
            try:
                with patch.object(self.store,"commit_worker_receipt",side_effect=crash):
                    self.step(Fake(),op,2)
            finally:os._exit(78)
        _,status=os.waitpid(pid,0)
        self.assertEqual(os.waitstatus_to_exitcode(status),77)
        self.assertEqual(self.store.get()["attempts"][0]["status"],"recorded")
        self.assertEqual(self.recover(op)[0]["status"],"finalized")
    def test_limits_and_corruption(self):
        with self.assertRaises(ValueError):self.step(Fake(),seconds=121)
        with patch.object(goals,"MAX_OPS",4):
            with self.assertRaises(ValueError):self.step(Fake())
        self.assertEqual(self.store.get()["format"],1)
        self.step(Fake())
        file=self.path/goals.FILE
        original=file.read_bytes();data=json.loads(original)
        data["attempts"][0]["result"]="tampered"
        file.write_text(json.dumps(data))
        with self.assertRaises(ValueError):self.store.get()
        with self.assertRaises(ValueError):self.step(Fake(),rev=5)
        file.write_bytes(original)
        self.assertEqual(self.store.get()["attempts"][0]["status"],"finalized")
    def test_reserved_capacity_preserves_pause_and_closure(self):
        with patch.object(goals,"MAX_OPS",6):
            model=Fake(callback=lambda:self.manual("pause",{"goal":self.gid}))
            result,rc=self.step(model)
            self.assertEqual(rc,0)
            self.assertEqual(result["goal_status"],"paused")
            self.assertEqual(self.store.get()["revision"],6)

    def test_pause_before_dispatch_no_call_and_no_refund(self):
        model=Fake();original=self.store.apply
        def pause(action,args,op,revision):
            result=original(action,args,op,revision)
            if action=="reserve-attempt":
                original("pause",{"goal":self.gid},oid(),result["current_revision"])
            return result
        with patch.object(self.store,"apply",side_effect=pause):
            r,rc=self.step(model)
        self.assertEqual(r["status"],"reserved_not_called");self.assertEqual(model.calls,0)
        self.assertEqual(self.store.get()["active"]["remaining"],110)
    def test_last_budget_elapsed_not_completed(self):
        r,rc=self.step(Fake(),seconds=120)
        self.assertEqual(rc,0);self.assertEqual(r["goal_status"],"elapsed")
        self.assertEqual(r["remaining"],0)

if __name__=="__main__":unittest.main()
