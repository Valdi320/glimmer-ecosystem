import os
import pathlib
import tempfile
import unittest
import uuid
from glimmer_core.goals import GoalStore
from glimmer_core.goal_run import run_steps,operation_id

def uid():return uuid.uuid4().hex

class GoalRunTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=GoalStore(pathlib.Path(self.temp.name)/"goals")
        self.store.initialize()
        self.goal=uid()
        self.store.apply("create",{"objective":"Fictional objective","seconds":180},self.goal,0)
        self.store.apply("resume",{"goal":self.goal},uid(),1)
        self.run_id=uid()
        self.calls=0
        self.addCleanup(self.temp.cleanup)
    def factory(self,seconds):
        owner=self
        class Model:
            def ask(self,messages,effort):
                owner.calls+=1
                return "Fictional step "+str(owner.calls)
        return Model()
    def invoke(self,steps=2,seconds=30,**kw):
        return run_steps(kw.get("factory",self.factory),self.store,self.goal,kw.get("run_id",self.run_id),kw.get("revision",2),seconds,steps,confirm_local_disclosure=kw.get("confirm",True))
    def test_multi_step_and_no_refund(self):
        r,rc=self.invoke(3)
        self.assertEqual(rc,0)
        self.assertEqual(r["status"],"authorized_steps_finished")
        self.assertEqual(self.calls,3)
        self.assertEqual(r["remaining"],90)
        self.assertEqual(len(r["receipts"]),3)
        self.assertEqual(self.store.get()["active"]["status"],"running")
    def test_replay_does_not_call(self):
        self.invoke(2)
        old=self.store.get()
        r,rc=self.invoke(4)
        self.assertEqual(rc,3)
        self.assertEqual(r["status"],"run_id_already_used_no_call")
        self.assertEqual(self.calls,2)
        self.assertEqual(self.store.get(),old)
    def test_disclosure_required(self):
        with self.assertRaises(ValueError):self.invoke(confirm=False)
        self.assertEqual(self.calls,0)
    def test_stale_revision(self):
        with self.assertRaises(ValueError):self.invoke(revision=1)
        self.assertEqual(self.calls,0)
    def test_time_exhausted(self):
        r,rc=self.invoke(3,seconds=90)
        self.assertEqual(rc,0)
        self.assertEqual(r["status"],"goal_elapsed_or_paused")
        self.assertEqual(self.calls,2)
        self.assertEqual(r["remaining"],0)
    def test_insufficient_budget(self):
        r,rc=self.invoke(3,seconds=100)
        self.assertEqual(rc,3)
        self.assertEqual(r["status"],"insufficient_remaining_budget")
        self.assertEqual(self.calls,1)
        self.assertEqual(r["remaining"],80)
    def test_failure_retains_reservation(self):
        owner=self
        class Bad:
            def ask(self,*a,**kw):
                owner.calls+=1
                raise TimeoutError("fixture")
        r,rc=self.invoke(3,factory=lambda n:Bad())
        self.assertEqual(rc,3)
        self.assertEqual(self.calls,1)
        self.assertEqual(self.store.get()["attempts"][0]["status"],"reserved")
        self.assertEqual(self.store.get()["active"]["remaining"],150)
    def test_pause_during_step(self):
        owner=self
        class Pausing:
            def ask(self,*a,**kw):
                owner.calls+=1
                rev=owner.store.get()["revision"]
                owner.store.apply("pause",{"goal":owner.goal},uid(),rev)
                return "Fictional result after pause"
        r,rc=self.invoke(3,factory=lambda n:Pausing())
        self.assertEqual(rc,3)
        self.assertEqual(self.calls,1)
        self.assertEqual(self.store.get()["active"]["status"],"paused")
        self.assertEqual(self.store.get()["attempts"][0]["status"],"finalized")
    def test_revision_change_not_silently_adopted(self):
        owner=self
        class Enqueue:
            def ask(self,*a,**kw):
                owner.calls+=1
                rev=owner.store.get()["revision"]
                owner.store.apply("enqueue",{"objective":"Unrelated","seconds":60},uid(),rev)
                return "Fictional result"
        r,rc=self.invoke(3,factory=lambda n:Enqueue())
        self.assertEqual(rc,3)
        self.assertEqual(self.calls,1)
        self.assertEqual(len(self.store.get()["queue"]),1)
    def test_bounds(self):
        for steps in (0,9,True):
            with self.assertRaises(ValueError):self.invoke(steps)
        self.assertEqual(self.calls,0)
    def test_distinct_id_across_indexes(self):
        self.assertEqual(len({operation_id(self.run_id,i) for i in range(1,9)}),8)
