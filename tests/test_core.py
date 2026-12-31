import argparse, contextlib, http.server, io, json, os, pathlib, tempfile, threading, unittest
from glimmer_core import router, session_text, model_profiles, planner, secure_files, logic_verify, cli

class Core(unittest.TestCase):
    def test_existing_selftests(self):
        router.selftest()
        logic_verify.selftest()
    def test_text_and_budget(self):
        self.assertEqual(session_text.plain("Árbol Ñ"),"arbol n")
        self.assertEqual(router.output_budget(1000,0,4096),2584)
        with self.assertRaises(router.ContextLimit):router.output_budget(4000,0,4096)
        self.assertTrue(router.tools_forbidden("Responde solo con los datos que te doy aquí, sin usar herramientas."))
    def test_model_profile_boundary(self):
        def profile(endpoint):
            return model_profiles.validate("test",{"kind":"local-api","endpoint":endpoint,"model":"synthetic"})
        self.assertEqual(profile("http://localhost:8000/v1")["endpoint"],"http://127.0.0.1:8000")
        for bad in ["https://127.0.0.1:8000","http://192.0.2.1:8000","http://localhost:8000/private",
                    "http://name:pass@localhost:8000","http://localhost:8000/?x=y"]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):profile(bad)
    def test_json_duplicate_and_schema(self):
        with self.assertRaises(ValueError):model_profiles.parse_arguments('{"a":1,"a":2}')
        with self.assertRaises(ValueError):model_profiles.parse_arguments('{"value":NaN}')
        with self.assertRaises(ValueError):model_profiles.parse_arguments('{"x":'+('['*65)+'0'+(']'*65)+'}')
        with self.assertRaises(ValueError):model_profiles.validate_arguments({"x":True},{"type":"object","properties":{"x":{"type":"integer"}}})
    def test_file_boundaries(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);regular=root/"regular"
            secure_files.write_new(regular,b"synthetic")
            self.assertEqual(secure_files.read(regular,100),b"synthetic")
            with self.assertRaises((ValueError,OSError)):secure_files.write_new(regular,b"overwriting")
            self.assertEqual(secure_files.read(regular,100),b"synthetic")
            with self.assertRaises((ValueError,OSError)):secure_files.read(regular,1)
            alias=root/"alias";alias.symlink_to(regular)
            with self.assertRaises((ValueError,OSError)):secure_files.read(alias,100)
            folder=root/"folder";folder.mkdir();inside=folder/"item";inside.write_text("synthetic")
            wrong=root/"dir_alias";wrong.symlink_to(folder,target_is_directory=True)
            with self.assertRaises((ValueError,OSError)):secure_files.read(wrong/"item",100)
    def test_plan_fail_closed_format(self):
        bad={"resumen":"x","pasos":[{"accion":"a","prueba":"b"},{"accion":"a","prueba":"c"}],"limites":"x"}
        with self.assertRaises(ValueError):planner.plan_steps(json.dumps(bad))
        with self.assertRaises(ValueError):planner.plan_steps('{"resumen":"x","resumen":"y","pasos":[{"accion":"a","prueba":"b"}],"limites":"x"}')
        bad["pasos"]=[{"accion":"a","prueba":""}]
        with self.assertRaises(ValueError):planner.plan_steps(json.dumps(bad))
    def test_solver_requires_explicit_path(self):
        with self.assertRaises(ValueError):logic_verify.rust_solver("synthetic")
    def test_refutation_repetition(self):
        p={"resumen":"test","pasos":[{"accion":"Design","prueba":"Verify"}],"limites":"No execution"}
        with self.assertRaises(ValueError):
            planner.plan_refine(json.dumps(p),lambda c,n:json.dumps({"decision":"cambiar","objecion":"defect","propuesta":p}),planner.plan_steps,lambda *_:None,"plan")
    def test_route_entry(self):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):rc=cli.main(["route","Hola","--tokens","800"])
        self.assertEqual(rc,0)
        self.assertEqual(json.loads(out.getvalue())["effort"],"low")

class MockModel(unittest.TestCase):
    def run_plan(self,answers,rounds=5,output=None):
        queue=list(answers); requests=[]
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*a):pass
            def do_POST(self):
                raw=self.rfile.read(int(self.headers["Content-Length"])); request=json.loads(raw);requests.append(request)
                if self.path!="/v1/chat/completions" or not queue:
                    self.send_error(400);return
                answer=queue.pop(0)
                data=json.dumps({"choices":[{"finish_reason":"stop","message":{"content":json.dumps(answer,ensure_ascii=False)}}]}).encode()
                self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
        with http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                cmd=["plan","--endpoint",f"http://127.0.0.1:{server.server_port}","--model","synthetic","--rounds",str(rounds),"--seconds","30","Design a safe synthetic inventory plan."]
                if output:cmd.extend(["--output",str(output)])
                stdout=io.StringIO()
                with contextlib.redirect_stdout(stdout):rc=cli.main(cmd)
                result=json.loads(stdout.getvalue())
            finally:server.shutdown();thread.join()
        self.assertTrue(all(not r.get("tools") and r["stream"] is False for r in requests))
        return rc,result,requests
    def test_local_client_refuses_redirect_and_tool_call(self):
        requests=[]
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*a):pass
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]));requests.append(self.path)
                if len(requests)==1:
                    self.send_response(302);self.send_header("Location","/other");self.end_headers();return
                response={"choices":[{"finish_reason":"tool_calls","message":{"content":None,"tool_calls":[{"id":"test","function":{"name":"synthetic","arguments":"{}"}}]}}]}
                data=json.dumps(response).encode()
                self.send_response(200);self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
        with http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                args=argparse.Namespace(endpoint=f"http://localhost:{server.server_port}",model="synthetic",context=32768,max_tokens=512,reasoning=False,auth_env=None,seconds=30,calls=3)
                model=cli.LocalModel(args);self.assertEqual(model.host,"127.0.0.1")
                with self.assertRaises(RuntimeError):model.ask([{"role":"user","content":"Synthetic test"}])
                with self.assertRaises(ValueError):model.ask([{"role":"user","content":"Synthetic test"}])
                self.assertEqual(requests,["/v1/chat/completions","/v1/chat/completions"])
            finally:server.shutdown();thread.join()
    def test_plan_revision_and_two_stable(self):
        p={"resumen":"Initial","pasos":[{"accion":"Design","prueba":"Verify"}],"limites":"No execution"}
        changed=dict(p,resumen="Updated")
        stable={"decision":"estable","objecion":"No defect material","propuesta":None}
        with tempfile.TemporaryDirectory() as d:
            output=pathlib.Path(d)/"plan.json"
            rc,r,requests=self.run_plan([p,{"decision":"cambiar","objecion":"Omitted test","propuesta":changed},stable,stable],output=output)
            self.assertEqual(rc,0);self.assertEqual(r["status"],"stable_design")
            self.assertEqual(r["plan"]["resumen"],"Updated")
            self.assertEqual(json.loads(output.read_text()),r)
            self.assertEqual(len(requests),4)
    def test_plan_budget_incomplete(self):
        p={"resumen":"Initial","pasos":[{"accion":"Design","prueba":"Verify"}],"limites":"No execution"}
        changed=dict(p,resumen="Updated")
        rc,r,_=self.run_plan([p,{"decision":"cambiar","objecion":"Omitted test","propuesta":changed},{"decision":"estable","objecion":"No defect material","propuesta":None}],rounds=2)
        self.assertEqual(rc,3);self.assertEqual(r["status"],"incomplete_design")
        self.assertEqual(r["plan"]["resumen"],"Updated")

if __name__=="__main__":unittest.main()
