import os
import unittest
from unittest.mock import patch
from glimmer_core import koka_qa as k
SOURCE="fun main()\n  println(3 + 4)\n"
def spec(source=SOURCE,mode="test",expected="7\n"):return {"source":source,"mode":mode,"expected_stdout":expected}
class Validate(unittest.TestCase):
    def test_explicit(self):self.assertEqual(k.validate(spec()),spec())
    def test_modes(self):
        for v in (spec(mode="run"),spec(mode="check"),spec(expected=None)):
            with self.assertRaises(ValueError):k.validate(v)
    def test_forbidden(self):
        for src in ("import other\n"+SOURCE,"extern foo\n"+SOURCE,"module main\n"+SOURCE):
            with self.assertRaises(ValueError):k.validate(spec(src))
    def test_extra(self):
        with self.assertRaises(ValueError):k.validate(dict(spec(),argv=["--autoinstall"]))
    def test_output_limits(self):
        with self.assertRaises(ValueError):k.validate(spec(expected="x"*8001))
    def test_consent(self):
        with patch.object(k,"tool_roots") as f:
            with self.assertRaises(ValueError):k.run(spec(),koka="/tmp/koka",koka_sha="0"*64,linker="/tmp/linker",linker_sha="1"*64)
            f.assert_not_called()
@unittest.skipUnless(os.environ.get("GLIMMER_KOKA_REAL")=="1","Explicit real isolated Koka QA")
class Real(unittest.TestCase):
    def run_it(self,x,**kw):
        opts={"koka":os.environ["GLIMMER_KOKA_ROOT"],"koka_sha":os.environ["GLIMMER_KOKA_SHA"],"linker":os.environ["GLIMMER_KOKA_LINKER"],"linker_sha":os.environ["GLIMMER_KOKA_LINKER_SHA"],"confirm":True}
        return k.run(x,**dict(opts,**kw))
    def test_correct(self):
        r=self.run_it(spec());self.assertEqual(r["status"],"tests_pass",r)
        self.assertEqual(len(r["artifact_sha256"]),64)
        self.assertEqual(r["steps"][-1]["output"],"7\n")
    def test_check(self):
        r=self.run_it(spec(mode="check",expected=None));self.assertEqual(r["status"],"check_pass",r)
        self.assertEqual(len(r["steps"]),2)
    def test_mutant(self):
        r=self.run_it(spec(SOURCE.replace("3 + 4","3 + 5")));self.assertEqual(r["status"],"test_failed_or_unconfirmed",r)
        self.assertEqual(r["steps"][-1]["output"],"8\n")
    def test_bad_type(self):
        r=self.run_it(spec("fun main()\n  println(1 + True)\n"));self.assertEqual(r["status"],"compile_failed_or_unconfirmed",r)
        self.assertEqual(len(r["steps"]),2)
    def test_runtime_hash(self):
        with self.assertRaises(ValueError):self.run_it(spec(),koka_sha="0"*64)
if __name__=="__main__":unittest.main()
