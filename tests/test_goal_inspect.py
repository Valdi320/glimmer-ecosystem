import pathlib
import tempfile
import unittest
import uuid
from glimmer_core.goals import GoalStore
from glimmer_core.goal_run import run_steps,operation_id
from glimmer_core.goal_worker import recover
from glimmer_core.goal_inspect import inspect_run
def uid():return uuid.uuid4().hex
class Inspect(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=GoalStore(pathlib.Path(self.temp.name)/"goals")
        self.store.initialize();self.goal=uid();self.run=uid()
        self.store.apply("create",{"objective":"Fictional objective","seconds":180},self.goal,0)
        self.store.apply("resume",{"goal":self.goal},uid(),1)
        self.calls=0;self.addCleanup(self.temp.cleanup)
    def inspect(self):
        state=self.store.get();r=inspect_run(self.store,self.goal,self.run)
        self.assertEqual(self.store.get(),state);self.assertFalse(r["state_changed"]);self.assertFalse(r["model_called"])
        self.assertIsNone(r["original_planned_steps"]);self.assertFalse(r["original_run_completion_proven"])
        return r
    def model(self,bad=False):
        owner=self
        class Model:
            def ask(self,*a,**kw):
                owner.calls+=1
                if bad:raise RuntimeError("Simulated interruption")
                return "Fictional answer"
        return Model()
    def start(self,bad=False):
        return run_steps(lambda n:self.model(bad),self.store,self.goal,self.run,2,30,2,confirm_local_disclosure=True)
    def test_empty(self):
        r=self.inspect();self.assertEqual(r["recommendation"],"no_matching_attempts_choose_explicit_run");self.assertEqual(r["observed_reserved_seconds"],0);self.assertEqual(self.calls,0)
    def test_finalized(self):
        r,rc=self.start();self.assertEqual(rc,0)
        i=self.inspect();self.assertEqual(i["observed_finalized"],2);self.assertEqual(i["observed_reserved_seconds"],60)
        self.assertEqual(i["recommendation"],"use_fresh_run_id_and_explicit_new_step_budget")
        self.assertNotIn("result",i["observed_attempts"][0]);self.assertEqual(self.calls,2)
    def test_interrupted_and_recovered(self):
        r,rc=self.start(True);self.assertEqual(rc,3)
        i=self.inspect();self.assertEqual(i["recommendation"],"inspect_and_explicitly_abandon_uncertain")
        self.assertEqual(i["pending_attempt"]["id"],operation_id(self.run,1));self.assertEqual(i["goal_remaining"],150)
        recover(self.store,i["pending_attempt"]["id"],uid(),i["revision"])
        i=self.inspect();self.assertEqual(i["observed_abandoned"],1);self.assertEqual(i["goal_remaining"],150)
        self.assertEqual(i["recommendation"],"use_fresh_run_id_and_explicit_new_step_budget");self.assertEqual(self.calls,1)
    def test_other_run_and_pause(self):
        self.start(True);self.run=uid();i=self.inspect()
        self.assertEqual(i["recommendation"],"resolve_other_pending_attempt_first")
        self.assertEqual(self.calls,1)
    def test_wrong_goal(self):
        with self.assertRaises(ValueError):inspect_run(self.store,uid(),self.run)
    def test_paused(self):
        self.store.apply("pause",{"goal":self.goal},uid(),2)
        i=self.inspect();self.assertEqual(i["recommendation"],"goal_not_currently_running")
    def test_recorded_needs_finalize(self):
        op=operation_id(self.run,1)
        self.store.apply("reserve-attempt",{"goal":self.goal,"seconds":30},op,2)
        self.store.commit_worker_receipt("record-attempt",{"attempt":op,"result":"Fictional record"},uid())
        i=self.inspect();self.assertEqual(i["recommendation"],"inspect_and_explicitly_recover_recorded")
        recover(self.store,op,uid(),i["revision"]);i=self.inspect();self.assertEqual(i["observed_finalized"],1);self.assertEqual(i["goal_remaining"],150);self.assertEqual(self.calls,0)
if __name__=="__main__":unittest.main()
