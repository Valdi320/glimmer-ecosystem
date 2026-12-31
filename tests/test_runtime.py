import os, pathlib, tempfile, time, unittest, subprocess
from glimmer_core.runtime import *

class Runtime(unittest.TestCase):
 def sample(self,a=10000,s=1000,v=15000,u=10,b=False):return Sample(a*KIB,s*KIB,v,u,b)
 def test_meminfo(self):
  self.assertEqual(meminfo("MemAvailable: 8192 kB\nSwapTotal: 2048 kB\nSwapFree: 1024 kB"),(8192,1024))
  with self.assertRaises(ValueError):meminfo("MemAvailable: 4 kB\nSwapTotal: 3 kB\nSwapFree: 4 kB")
 def test_gpu_fields(self):
  self.assertEqual(gpu_sample("15263, 14\n"),(15263,14))
  for data in ("1, 1\n2, 2","0, 101","N/A, 5"):
   with self.assertRaises(ValueError):gpu_sample(data)
 def test_preflight(self):
  self.assertEqual(preflight([self.sample()]*6,"cuda",8192,14336),"")
  for x in (self.sample(a=8191),self.sample(v=14335),self.sample(u=26),self.sample(b=True)):
   self.assertTrue(preflight([self.sample()]*5+[x],"cuda",8192,14336))
  self.assertTrue(preflight([self.sample()]*5+[self.sample(s=1065)],"cuda",8192,14336))
  self.assertTrue(preflight([self.sample()]*5,"cuda",8192,14336))
 def test_exact_stop_thresholds(self):
  self.assertEqual(stop_reason(self.sample(a=2048,s=1512,v=512),1000*KIB,"cuda"),"")
  for x in (self.sample(a=2047),self.sample(s=1513),self.sample(v=511),self.sample(b=True)):
   self.assertTrue(stop_reason(x,1000*KIB,"cuda"))
  self.assertEqual(stop_reason(self.sample(v=0),1000*KIB,"cpu"),"")
 def test_command_local(self):
  c=command("llama-server","model.gguf","key",18119,"demo",32768,"cpu","standard")
  self.assertEqual(c[c.index("--host")+1],"127.0.0.1");self.assertEqual(c[c.index("-ngl")+1],"0")
  self.assertNotIn("--model-draft",c)
  with self.assertRaises(ValueError):command("engine","model","key",80,"demo",32768,"cpu","standard")
 def test_dflash_exact(self):
  c=command("llama-server","model.gguf","key",18119,"demo",32768,"cuda","dflash2","draft.gguf")
  self.assertEqual(c[c.index("--spec-type")+1],"draft-dflash2")
  self.assertEqual(c[c.index("--spec-draft-n-max")+1],"15")
  self.assertEqual(c[c.index("-ctkd")+1],"q4_0")
  with self.assertRaises(ValueError):command("engine","model","key",18119,"demo",32768,"cpu","dflash2","draft")
 def test_private_lock(self):
  with tempfile.TemporaryDirectory() as d:
   with runtime_lock(d):
    with self.assertRaises(RuntimeError):
     with runtime_lock(d):pass
   with runtime_lock(d):pass
   os.chmod(d,0o755)
   with self.assertRaises(ValueError):
    with runtime_lock(d):pass
 def test_private_key(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/"key";p.write_text("test-only-fictitious-1234\n");p.chmod(0o600)
   self.assertEqual(private_key_file(p),p)
   p.chmod(0o644)
   with self.assertRaises(ValueError):private_key_file(p)
 def test_owned_worker_stop(self):
  # Only this synthetic child is terminated; no actual engine or GPU.
  child=subprocess.Popen(["/usr/bin/sleep","30"])
  try:
   rc,reason=supervise(child,lambda:self.sample(a=1024),1000*KIB,"cuda",lambda:False,time.monotonic()+5,.01)
   self.assertEqual(rc,75);self.assertTrue(reason);self.assertIsNotNone(child.poll())
  finally:
   if child.poll() is None:child.kill();child.wait()
 def test_monitor_failure_stops_owned_worker(self):
  child=subprocess.Popen(["/usr/bin/sleep","30"])
  try:
   def failed():raise OSError("monitor lost")
   rc,reason=supervise(child,failed,1000*KIB,"cuda",lambda:False,time.monotonic()+5,.01)
   self.assertEqual(rc,75);self.assertEqual(reason,"resource monitor unavailable");self.assertIsNotNone(child.poll())
  finally:
   if child.poll() is None:child.kill();child.wait()
 def test_worker_exit(self):
  child=subprocess.Popen(["/usr/bin/true"])
  rc,reason=supervise(child,lambda:self.sample(),1000*KIB,"cuda",lambda:False,time.monotonic()+5,.01)
  self.assertEqual((rc,reason),(0,""))

if __name__=="__main__":unittest.main()
