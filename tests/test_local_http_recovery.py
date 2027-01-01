import json,threading,time,unittest,socketserver
from types import SimpleNamespace
from glimmer_core.cli import LocalModel
from glimmer_core.tool_chat import ToolModel

GOOD=json.dumps({'choices':[{'finish_reason':'stop','message':{'content':'ok','role':'assistant'}}]}).encode()
class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address=True
    daemon_threads=True
class Request(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            self.rfile.readline();headers={}
            while True:
                x=self.rfile.readline()
                if x in (b'\r\n',b''):break
                key,value=x.split(b':',1);headers[key.lower()]=value.strip()
            self.rfile.read(int(headers.get(b'content-length',b'0')))
            mode=self.server.mode;body=GOOD if mode!='oversize' else b'x'*(1024*1024+1)
            if mode=='malformed':self.wfile.write(b'not-http\r\n\r\n');return
            head=b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: '+str(len(body)).encode()+b'\r\nConnection: close\r\n\r\n'
            if mode=='slow-header':
                for ch in head:self.wfile.write(bytes([ch]));time.sleep(.12)
                self.wfile.write(body)
            elif mode.startswith('slow-body'):
                if mode.endswith('keepalive'):head=head.replace(b'Connection: close',b'Connection: keep-alive')
                self.wfile.write(head)
                for ch in body:self.wfile.write(bytes([ch]));time.sleep(.12)
            else:self.wfile.write(head+body)
        except (BrokenPipeError,ConnectionResetError):pass
class Deadline(unittest.TestCase):
    def run_exchange(self,kind,mode):
        server=Server(('127.0.0.1',0),Request);server.mode=mode;thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True);thread.start()
        try:
            args=SimpleNamespace(endpoint=f'http://127.0.0.1:{server.server_address[1]}',model='fiction',context=32768,max_tokens=256,auth_env=None,reasoning=False,seconds=1,calls=1)
            model=kind(args);messages=[{'role':'user','content':'fiction'}];start=time.monotonic()
            call=lambda:model.ask(messages) if kind is LocalModel else model.packet(messages,[])
            if mode.startswith('slow'):
                with self.assertRaises(TimeoutError):call()
                self.assertLess(time.monotonic()-start,1.8)
            elif mode=='oversize':
                with self.assertRaises(ValueError):call()
            elif mode=='malformed':
                with self.assertRaises(RuntimeError):call()
            else:
                self.assertEqual(call(),'ok' if kind is LocalModel else json.loads(GOOD))
        finally:server.shutdown();server.server_close();thread.join()

def make(kind,mode):
    def test(self):self.run_exchange(kind,mode)
    return test
for kind in (LocalModel,ToolModel):
    for mode in ('slow-header','slow-body-close','slow-body-keepalive','normal','oversize','malformed'):
        setattr(Deadline,'test_'+kind.__name__+'_'+mode.replace('-','_'),make(kind,mode))

class RealCLI(unittest.TestCase):
    def run_cli(self,tool):
        import pathlib,tempfile,subprocess
        from glimmer_core.session_store import Store
        from glimmer_core.project_capabilities import Registry
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td);root=p/'project';root.mkdir();f=root/'main.txt';f.write_text('fictional original')
            store=Store(p/'store');store.initialize();reg=Registry(p/'registry');reg.initialize();reg.grant('demo',str(root),'.',['project_read'])
            server=Server(('127.0.0.1',0),Request);server.mode='slow-header';thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.02},daemon=True);thread.start()
            try:
                common=['--endpoint',f'http://127.0.0.1:{server.server_address[1]}','--model','fiction','--seconds','1']
                cmd=[str(pathlib.Path(__file__).resolve().parents[1]/'glimmer')]
                if tool:cmd+=['tool-chat','--registry',str(p/'registry'),'--grant','demo','--allow','project_read','--confirm-local-disclosure']+common
                else:cmd+=['chat','--store',str(p/'store')]+common
                start=time.monotonic();result=subprocess.run(cmd,input='fictional request',text=True,capture_output=True,timeout=4)
                self.assertIn(result.returncode,(2,3));self.assertLess(time.monotonic()-start,2.4)
                self.assertEqual(store.inspect()['sessions'],[]);self.assertEqual(f.read_text(),'fictional original')
                if tool:self.assertEqual(json.loads(result.stdout)['reads'],0)
            finally:server.shutdown();server.server_close();thread.join()
    def test_chat_no_session_on_deadline(self):self.run_cli(False)
    def test_tool_chat_no_read_on_deadline(self):self.run_cli(True)
