import io,json,os,pathlib,pty,re,select,subprocess,sys,threading,time,unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from glimmer_core import terminal_view as ui

class TTY(io.StringIO):
    def isatty(self):return True

class TerminalView(unittest.TestCase):
    def test_sanitize_every_text(self):
        out=TTY();term=ui.Terminal(out,{"TERM":"xterm"})
        term.banner("model\x1b]52;x\x07\u202e",32768)
        term.result({"status":"saved","mode":"smart","text":"hola\x1b[31m\x00\r\u2066"},.1)
        raw=out.getvalue();clean=re.sub(r"\x1b\[[0-9;]*m","",raw)
        self.assertIn("hola",clean);self.assertNotIn("\x1b",clean);self.assertNotIn("\x07",clean);self.assertNotIn("\u202e",clean);self.assertNotIn("\u2066",clean)
        self.assertIn("Conversación guardada",clean)
    def test_plain_no_color_and_design_only(self):
        out=TTY();term=ui.Terminal(out,{"TERM":"xterm","NO_COLOR":""})
        term.result({"status":"stable_design","mode":"smart","plan":{"resumen":"Diseño","pasos":[{"accion":"Crear","prueba":"Comprobar"}],"limites":"Sin acción"},"storage":"ephemeral"},.2)
        text=out.getvalue();self.assertNotIn("\x1b",text);self.assertIn("no se ha ejecutado",text);self.assertIn("Comprobación: Comprobar",text)
    def test_actual_metrics_only(self):
        out=TTY();term=ui.Terminal(out,{"TERM":"dumb"})
        term.event({"phase":"complete","seconds":1.25})
        self.assertNotIn("tokens",out.getvalue())
        term.event({"phase":"complete","seconds":.5,"completion_tokens":12})
        self.assertIn("12 tokens declarados por el motor",out.getvalue())
        self.assertNotIn("tokens/s",out.getvalue())

class LocalHandler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_POST(self):
        payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        hostile=payload["messages"][-1]["content"]=="Hola hostil"
        content="Respuesta de prueba"+(" \x1b]52;x\x07\u202e" if hostile else "")
        data={"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":content}}],"usage":{"completion_tokens":8}}
        raw=json.dumps(data).encode();self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)

class Interface(unittest.TestCase):
    def setUp(self):
        self.server=ThreadingHTTPServer(("127.0.0.1",0),LocalHandler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
        self.cmd=[sys.executable,"-B","-m","glimmer_core","assistant","--interactive","--endpoint",f"http://127.0.0.1:{self.server.server_port}","--model","fixture"]
    def test_pipe_keeps_json(self):
        r=subprocess.run(self.cmd,input="/estado\nHola\n/salir\n",text=True,capture_output=True,timeout=10)
        self.assertEqual(r.returncode,0,r.stderr);rows=[json.loads(line) for line in r.stdout.splitlines()]
        self.assertEqual(rows[0]["status"],"mode");self.assertEqual(rows[1]["status"],"ephemeral")
        self.assertIn("Respuesta de prueba",rows[1]["text"]);self.assertNotIn("Consulta terminada",r.stdout)
    def test_hostile_model_output_refused(self):
        r=subprocess.run(self.cmd,input="Hola hostil\n/salir\n",text=True,capture_output=True,timeout=10)
        self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)["status"],"refused");self.assertNotIn("\x1b",r.stdout)
    def test_pty_human_color_and_explicit_json(self):
        for extra in ([],["--json"]):
            env=dict(os.environ,TERM="xterm-256color",PYTHONDONTWRITEBYTECODE="1");env.pop("NO_COLOR",None)
            master,slave=pty.openpty()
            p=subprocess.Popen(self.cmd+extra,stdin=slave,stdout=slave,stderr=slave,env=env);os.close(slave)
            try:
                os.write(master,b"/estado\nHola\n/salir\n");output=b"";end=time.monotonic()+12
                while time.monotonic()<end:
                    if select.select([master],[],[],.1)[0]:
                        try:chunk=os.read(master,65536)
                        except OSError:break
                        if not chunk:break
                        output+=chunk
                    if p.poll() is not None and not select.select([master],[],[],0)[0]:break
                self.assertEqual(p.wait(timeout=2),0)
                text=output.decode("utf-8",errors="replace")
                if extra:self.assertNotIn("\x1b[",text);self.assertIn('"status": "ephemeral"',text)
                else:
                    self.assertIn("GLIMMER",text);self.assertIn("\x1b[",text);self.assertIn("Respuesta de prueba",text);self.assertIn("8 tokens declarados",text)
                    self.assertNotIn("\x1b]52",text);self.assertNotIn("\u202e",text)
            finally:
                os.close(master)
                if p.poll() is None:p.terminate();p.wait(timeout=2)
