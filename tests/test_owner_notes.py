import json,os,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import owner_notes as n
PROFILE={"kind":"local-api","endpoint":"http://127.0.0.1:18119/v1","model":"fixture","context":32768,"max_output":1024,"reasoning":False,"stream":False,"tools":False}
class Model:
    def __init__(self,result=None):self.profile=PROFILE;self.calls=[];self.result=result or {"status":"grounded","answer":"Blue.","refs":["general/favorite"]}
    def ask(self,messages,effort):self.calls.append(messages);return json.dumps(self.result)
class Notes(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="owner-notes-");self.addCleanup(self.temp.cleanup)
        self.path=pathlib.Path(self.temp.name)/"store";self.store=n.Notes(str(self.path));self.store.initialize()
    def put(self,scope="general",key="favorite",value="Favorite color is blue.",revision=0,**kw):
        return self.store.mutate(scope,key,revision,value=value,confirm=True,**kw)
    def test_empty(self):
        self.assertEqual(self.store.status()["notes"],[]);self.assertEqual(self.store.status()["revision"],0)
    def test_explicit_and_stale(self):
        with self.assertRaises(ValueError):self.store.mutate("general","favorite",0,value="blue")
        self.put()
        with self.assertRaises(ValueError):self.put(key="other",revision=0)
    def test_replace_and_forget(self):
        self.put()
        with self.assertRaises(ValueError):self.put(value="Red.",revision=1)
        self.put(value="Red.",revision=1,replace=True)
        self.assertEqual(self.store.select(["general/favorite"])["notes"][0]["text"],"Red.")
        with self.assertRaises(ValueError):self.store.mutate("general","favorite",1,forget=True,confirm=True)
        self.store.mutate("general","favorite",2,forget=True,confirm=True)
        self.assertEqual(self.store.status()["notes"],[])
    def test_noop(self):
        self.put();self.assertEqual(self.put(revision=1)["revision"],1)
    def test_scope_and_search(self):
        self.put();self.put(scope="project-demo",key="other",value="Favorite color is red.",revision=1)
        self.assertEqual([x["ref"] for x in self.store.search("general","favorite color")["hits"]],["general/favorite"])
        self.assertEqual([x["ref"] for x in self.store.search("project-demo","favorite color")["hits"]],["project-demo/other"])
    def test_long_note_search_tail(self):
        self.put(value="alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau upsilon finalword")
        self.assertEqual(len(self.store.search("general","finalword")["hits"]),1)
    def test_secret_and_private(self):
        for v in ("password: synthetic-fixture-value","Do not remember this outside this chat","No guardes esto","x"*601):
            with self.subTest(v=v[:20]),self.assertRaises(ValueError):self.put(value=v)
    def test_scope_and_nontext(self):
        for scope,key in (("../scope","favorite"),("general","api-key"),("unknown","favorite")):
            with self.assertRaises(ValueError):self.put(scope=scope,key=key)
    def test_corruption(self):
        (self.path/n.FILE).write_text('{"format":1,"format":1}')
        with self.assertRaises(ValueError):self.store.status()
    def test_link(self):
        p=self.path/n.FILE;p.unlink();p.symlink_to("/etc/passwd")
        with self.assertRaises(OSError):self.store.status()
    def test_exact_disclosure(self):
        self.put();self.put(scope="project-demo",key="other",value="Project private detail.",revision=1)
        p=n.preview(self.store,["general/favorite"],"What is my favorite color?",PROFILE);m=Model()
        r=n.answer(self.store,["general/favorite"],"What is my favorite color?",PROFILE,p["approval"],m)
        self.assertEqual(r["refs"],["general/favorite"]);self.assertFalse(r["answer_verified"]);self.assertEqual(len(m.calls),1)
        self.assertNotIn("Project private detail.",m.calls[0][1]["content"]);self.assertEqual(self.store.status()["revision"],2)
    def test_stale_disclosure(self):
        self.put();p=n.preview(self.store,["general/favorite"],"What is my favorite color?",PROFILE);self.put(value="Red.",revision=1,replace=True);m=Model()
        with self.assertRaises(ValueError):n.answer(self.store,["general/favorite"],"What is my favorite color?",PROFILE,p["approval"],m)
        self.assertEqual(m.calls,[])
    def test_invented_citation(self):
        self.put();p=n.preview(self.store,["general/favorite"],"Question?",PROFILE);m=Model({"status":"grounded","answer":"Invented","refs":["general/other"]})
        with self.assertRaises(ValueError):n.answer(self.store,["general/favorite"],"Question?",PROFILE,p["approval"],m)
    def test_changed_question(self):
        self.put();p=n.preview(self.store,["general/favorite"],"Question?",PROFILE);m=Model()
        with self.assertRaises(ValueError):n.answer(self.store,["general/favorite"],"Different?",PROFILE,p["approval"],m)
        self.assertEqual(m.calls,[])

class Interactive(unittest.TestCase):
    setUp=Notes.setUp
    put=Notes.put
    def test_commands_without_model(self):
        controller=n.NoteCommands(self.store)
        def fail(_):self.fail("Local write must not create model")
        self.assertEqual(controller.handle("/recuerda general/favorite Favorite color is blue.",fail,PROFILE)["status"],"note_saved")
        self.assertEqual(controller.handle("/nota general/favorite",fail,PROFILE)["text"],"Favorite color is blue.")
        self.assertIn("general/favorite",controller.handle("/memoria general",fail,PROFILE)["text"])
        self.assertEqual(controller.handle("/actualizanota general/favorite Favorite color is red.",fail,PROFILE)["status"],"note_saved")
        self.assertEqual(controller.handle("/olvida general/favorite",fail,PROFILE)["status"],"note_forgotten")
    def test_review_and_single_confirmation(self):
        self.put();controller=n.NoteCommands(self.store);m=Model()
        def factory(_):return m
        r=controller.handle("/preguntamemoria general/favorite What is my favorite color?",factory,PROFILE)
        self.assertEqual(m.calls,[]);token=r["data"]["approval"]
        a=controller.handle("/confirmamemoria "+token,factory,PROFILE);self.assertEqual(a["status"],"note_answer")
        self.assertEqual(len(m.calls),1)
        with self.assertRaises(ValueError):controller.handle("/confirmamemoria "+token,factory,PROFILE)
    def test_review_cancelled_by_new_turn(self):
        self.put();controller=n.NoteCommands(self.store);m=Model();factory=lambda _:m
        r=controller.handle("/preguntamemoria general/favorite Question?",factory,PROFILE)
        self.assertIsNone(controller.handle("New ordinary question",factory,PROFILE))
        with self.assertRaises(ValueError):controller.handle("/confirmamemoria "+r["data"]["approval"],factory,PROFILE)
        self.assertEqual(m.calls,[])
    def test_stale_review_refused_before_model(self):
        self.put();controller=n.NoteCommands(self.store)
        def fail(_):self.fail("Stale approval must not create model")
        r=controller.handle("/preguntamemoria general/favorite Question?",fail,PROFILE)
        self.put(value="Red.",revision=1,replace=True)
        with self.assertRaises(ValueError):controller.handle("/confirmamemoria "+r["data"]["approval"],fail,PROFILE)

class RealTransport(unittest.TestCase):
    def test_interactive_loopback(self):
        import http.server,select,subprocess,sys,threading
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*_):pass
            def do_POST(self):
                length=int(self.headers["Content-Length"])
                packet=json.loads(self.rfile.read(length));self.server.received.append(packet)
                body=json.dumps({"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"status":"grounded","answer":"Blue test value.","refs":["general/favorite"]})}}]}).encode()
                self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
        with tempfile.TemporaryDirectory(prefix="note-http-") as raw, http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
            server.received=[];thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                root=pathlib.Path(raw)/"store";store=n.Notes(str(root));store.initialize()
                store.mutate("project-demo","unselected",0,value="hidden synthetic RUBI-991",confirm=True)
                args=[sys.executable,"-B","-m","glimmer_core.assistant","--interactive","--json","--notes-store",str(root),"--endpoint",f"http://127.0.0.1:{server.server_port}","--model","fixture","--max-tokens","1024"]
                proc=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1)
                try:
                    def send(line):
                        proc.stdin.write(line+"\n");proc.stdin.flush()
                        if not select.select([proc.stdout],[],[],5)[0]:self.fail("Assistant output timeout")
                        return json.loads(proc.stdout.readline())
                    self.assertEqual(send("/recuerda general/favorite Favorite color is blue.")["status"],"note_saved")
                    p=send("/preguntamemoria general/favorite Favorite color?")
                    self.assertEqual(p["status"],"note_preview");self.assertEqual(server.received,[])
                    confirmed=send("/confirmamemoria "+p["data"]["approval"])
                    self.assertEqual(confirmed["status"],"note_answer")
                    self.assertEqual(len(server.received),1)
                    self.assertNotIn("RUBI-991",json.dumps(server.received[0]))
                    self.assertIn("Favorite color is blue.",json.dumps(server.received[0]))
                    self.assertEqual(send("/estado")["mode"],"smart")
                    proc.stdin.write("/salir\n");proc.stdin.flush()
                    stdout,stderr=proc.communicate(timeout=5);self.assertEqual(proc.returncode,0,stderr)
                finally:
                    if proc.poll() is None:proc.kill();proc.communicate(timeout=5)
            finally:server.shutdown();thread.join(2)
