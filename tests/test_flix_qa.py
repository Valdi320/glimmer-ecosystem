import os
import unittest
from unittest.mock import patch
from glimmer_core import flix_qa as f
SOURCE="def double(x: Int32): Int32 = x * 2\n"
CASES=[{"expected":"6","actual":"double(3)"},{"expected":"0","actual":"double(0)"}]
def spec(source=SOURCE,mode="test",cases=CASES):return {"source":source,"mode":mode,"cases":cases}
def step(out,rc=0):return {"returncode":rc,"timeout":False,"output_incomplete":False,"output":out}
def receipt(count,failed=0,skipped=0):
    return f.BANNER+"\nRunning "+str(count)+" tests...\n"+"\n".join("  PASS glimmerTest"+str(i).zfill(2)+" 5.0ms" for i in range(1,count+1))+"\nPassed: "+str(count)+", Failed: "+str(failed)+". Skipped: "+str(skipped)+". Elapsed: 9.9ms.\n"
class Validate(unittest.TestCase):
    def test_explicit(self):self.assertEqual(f.validate(spec()),spec())
    def test_source_disallowed(self):
        for src in ("@Test\n"+SOURCE,"import java.lang.System\n"+SOURCE):
            with self.assertRaises(ValueError):f.validate(spec(src))
    def test_modes(self):
        for mode,cs in (("run",CASES),("check",CASES),("test",[])):
            with self.assertRaises(ValueError):f.validate(spec(mode=mode,cases=cs))
    def test_case(self):
        for cs in ([{"expected":"1","actual":"x\n@Test"}],CASES+CASES,[{"expected":"1","actual":"x; y"}],[{"expected":"1","actual":"x","extra":"y"}]):
            with self.assertRaises(ValueError):f.validate(spec(cases=cs))
    def test_count(self):
        self.assertEqual(f.classify(step(receipt(2)),"test",2),"tests_pass")
        colored=receipt(2).replace("  PASS ","  \x1b[48;2;57;181;74m PASS \x1b[0m ")
        self.assertEqual(f.classify(step(colored),"test",2),"tests_pass")
        for out in (receipt(0),receipt(1),receipt(2,failed=1),receipt(2,skipped=1),receipt(2).replace("glimmerTest02","other")):
            self.assertEqual(f.classify(step(out),"test",2),"failed_or_unconfirmed")
        self.assertEqual(f.classify(step(receipt(2),1),"test",2),"failed_or_unconfirmed")
    def test_no_consent(self):
        with patch.object(f,"bundle") as b:
            with self.assertRaises(ValueError):f.run(spec(),root="/tmp/fixture",expected_sha="0"*64)
            b.assert_not_called()
@unittest.skipUnless(os.environ.get("GLIMMER_FLIX_REAL")=="1","Explicit real isolated Flix QA")
class Real(unittest.TestCase):
    def execute(self,x):return f.run(x,root=os.environ["GLIMMER_FLIX_ROOT"],expected_sha=os.environ["GLIMMER_FLIX_SHA"],confirm=True)
    def test_check(self):
        r=self.execute(spec(mode="check",cases=[]));self.assertEqual(r["status"],"check_pass",r)
    def test_correct(self):
        r=self.execute(spec());self.assertEqual(r["status"],"tests_pass",r)
    def test_mutant(self):
        r=self.execute(spec(SOURCE.replace("x * 2","x + 1")));self.assertEqual(r["status"],"failed_or_unconfirmed",r)
    def test_bad_type(self):
        r=self.execute(spec("def double(x: Int32): Int32 = true",mode="check",cases=[]));self.assertEqual(r["status"],"failed_or_unconfirmed",r)
    def test_runtime_hash(self):
        with self.assertRaises(ValueError):f.run(spec(),root=os.environ["GLIMMER_FLIX_ROOT"],expected_sha="0"*64,confirm=True)
if __name__=="__main__":unittest.main()
