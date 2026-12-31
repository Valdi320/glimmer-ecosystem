import argparse, json, os, pathlib, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from glimmer_core.chat import chat
from glimmer_core.cli import LocalModel
from glimmer_core.session_store import Store

class Mock:
 def __init__(self,answer="Test reply"):self.answer=answer;self.received=[]
 def ask(self,messages,effort="medium"):self.received.append(messages);return self.answer

class Conversation(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.store=Store(pathlib.Path(self.tmp.name)/"store");self.store.initialize()
 def tearDown(self):self.tmp.cleanup()
 def test_ephemeral(self):
  m=Mock();out,rc=chat(m,"Question")
  self.assertEqual((out,rc),({"status":"ephemeral","text":"Test reply"},0));self.assertEqual(self.store.inspect()["sessions"],[])
 def test_new_and_resume(self):
  m=Mock("First");a,rc=chat(m,"Fictional marker",self.store);self.assertEqual(rc,0)
  sid=a["session"];self.assertEqual(a["count"],2)
  n=Mock("Second");b,rc=chat(n,"Repeat it",self.store,sid)
  self.assertEqual((rc,b["session"],b["count"]),(0,sid,4))
  self.assertEqual(n.received[0][1]["content"],"Fictional marker")
  self.assertEqual([x["role"] for x in self.store.get(sid)["messages"]],["user","assistant","user","assistant"])
 def test_no_implicit_store(self):
  with self.assertRaises(ValueError):chat(Mock(),"Question",sid="a"*32)
 def test_model_failure_no_write(self):
  class Failing:
   def ask(self,*a,**k):raise RuntimeError("model failure")
  with self.assertRaises(RuntimeError):chat(Failing(),"Question",self.store)
  self.assertEqual(self.store.inspect()["sessions"],[])
 def test_conflict_no_retry(self):
  a,_=chat(Mock(),"Start",self.store);sid=a["session"];store=self.store
  class OtherWriter:
   calls=0
   def ask(self,*a,**k):
    self.calls+=1;store.append(sid,[{"role":"user","content":"Concurrent"}],2);return "Late answer"
  model=OtherWriter();result,rc=chat(model,"Question",self.store,sid)
  self.assertEqual((rc,result["status"],model.calls),(3,"unsaved",1))
  self.assertEqual(len(store.get(sid)["messages"]),3)
 def test_invalid_model_output(self):
  with self.assertRaises(ValueError):chat(Mock(""),"Question",self.store)
  self.assertEqual(self.store.inspect()["sessions"],[])

 def test_real_local_mock_endpoint_and_history(self):
  seen=[]
  class Handler(BaseHTTPRequestHandler):
   def log_message(self,*a):pass
   def do_POST(self):
    q=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    seen.append(q)
    text="NACAR-17" if len(seen)>1 and any(x.get("content")=="Remember NACAR-17" for x in q["messages"][:-1]) else "OK"
    data=json.dumps({"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":text}}]}).encode()
    self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
  server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
  thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
  try:
   def model():return LocalModel(argparse.Namespace(endpoint="http://127.0.0.1:"+str(server.server_port),model="synthetic",context=32768,max_tokens=512,reasoning=False,auth_env=None,seconds=10,calls=1))
   a,_=chat(model(),"Remember NACAR-17",self.store)
   b,rc=chat(model(),"What was it?",self.store,a["session"])
   self.assertEqual((rc,b["text"],b["count"]),(0,"NACAR-17",4))
   self.assertEqual(len(seen),2);self.assertTrue(all(not q.get("tools") for q in seen))
  finally:server.shutdown();server.server_close();thread.join()

if __name__=="__main__":unittest.main()
