import pathlib,tempfile,unittest,os
from glimmer_core import local_docs as d
class Search(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="local-docs-fixture-");self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name)/"docs";self.root.mkdir()
        (self.root/"arithmetic.md").write_text("# Checked arithmetic\nThe checked_add method returns None on overflow.\nUse checked_add to detect overflow.\n")
        (self.root/"strings.md").write_text("# Strings\nString can be UTF-8.\n")
        (self.root/"thread.rs").write_text("// ordinary code\n/// Use thread::scope for scoped threads.\npub fn scope() {}\n")
        self.roots=[{"label":"fixture","root":str(self.root)}]
    def search(self,q,**kw):return d.search(self.roots,q,confirm=True,**kw)
    def test_exact_and_alias(self):
        r=self.search("desbordamiento checked_add");h=r["hits"][0]
        self.assertEqual(h["path"],"arithmetic.md");self.assertIn("checked_add",h["excerpt"]);self.assertFalse(r["network_used"])
        self.assertEqual(d.source("fixture",str(self.root),h["path"],h["file_sha256"],h["start_line"],h["end_line"],confirm=True)["excerpt_sha256"],h["excerpt_sha256"])
    def test_rust_doc(self):
        r=self.search("hilos thread scope");self.assertEqual(r["hits"][0]["path"],"thread.rs")
        self.assertIn("/// Use thread::scope",r["hits"][0]["excerpt"]);self.assertNotIn("ordinary code",r["hits"][0]["excerpt"])
    def test_scope_disambiguation(self):
        (self.root/"variable-scope.md").write_text("# Scope\nThis variable scope is for a block, not threads.")
        (self.root/"threads.md").write_text("# Threads\nThread scope for concurrency and thread lifetimes.\n")
        r=self.search("hilos scope concurrencia")
        self.assertIn(r["hits"][0]["path"],("threads.md","thread.rs"))
        self.assertIn("hilos",r["hits"][0]["matched_query_concepts"])
    def test_missing_symbol_is_explicit(self):
        r=self.search("desbordamiento nonexistent_symbol");h=r["hits"][0]
        self.assertIn("nonexistent_symbol",h["unmatched_query_concepts"])
    def test_changed_source(self):
        h=self.search("overflow")["hits"][0];(self.root/h["path"]).write_text("changed")
        with self.assertRaises(ValueError):d.source("fixture",str(self.root),h["path"],h["file_sha256"],h["start_line"],h["end_line"],confirm=True)
    def test_hidden_and_symlink(self):
        (self.root/".hidden.md").write_text("checked_add overflow")
        (self.root/"other.md").symlink_to("/etc/passwd")
        (self.root/"api-key.txt").write_text("checked_add overflow")
        r=self.search("overflow");self.assertEqual([x["path"] for x in r["hits"]],["arithmetic.md"])
        self.assertGreaterEqual(r["counters"]["excluded_entries"],3)
    def test_sensitive_and_binary(self):
        (self.root/"sensitive.md").write_text("overflow password: synthetic-fixture-value")
        (self.root/"binary.md").write_bytes(b"overflow\0")
        r=self.search("overflow");self.assertEqual([x["path"] for x in r["hits"]],["arithmetic.md"])
        self.assertEqual(r["counters"]["excluded_files"],2)
    def test_hardlink(self):
        os.link(self.root/"arithmetic.md",self.root/"copy.md")
        r=self.search("overflow");self.assertEqual(r["hits"],[]);self.assertEqual(r["counters"]["excluded_files"],2)
    def test_no_match(self):self.assertEqual(self.search("unmatchedquux")["hits"],[])
    def test_confirmation_and_scope(self):
        with self.assertRaises(ValueError):d.search(self.roots,"overflow")
        with self.assertRaises(ValueError):d.search(self.roots+self.roots,"overflow",confirm=True)
        with self.assertRaises(ValueError):self.search("password: synthetic-fixture-value")
    def test_root_symlink(self):
        link=pathlib.Path(self.temp.name)/"link";link.symlink_to(self.root)
        with self.assertRaises(OSError):d.search([{"label":"linked","root":str(link)}],"overflow",confirm=True)
    def test_clip(self):
        lines=["a"*2500+"\n","b"*200+"\n"];r=d.clipped(lines,0,2);self.assertEqual(len(r[0]),2600);self.assertEqual(r[1],2);self.assertTrue(r[2])

class Reviewed(unittest.TestCase):
    setUp=Search.setUp
    profile={"kind":"local-api","endpoint":"http://127.0.0.1:18119/v1","model":"fixture","context":32768,"max_output":1024,"reasoning":False,"stream":False,"tools":False}
    def preview(self,q="overflow",question="What happens on overflow?"):
        return d.preview(self.roots,q,question,self.profile,confirm=True)
    def test_exact_disclosure(self):
        p=self.preview();ref=p["payload"]["documentation"][0]["ref"]
        class Model:
            profile=self.profile
            calls=[]
            def ask(self,messages,effort):
                self.calls.append(messages);return __import__("json").dumps({"status":"grounded","answer":"Returns None.","refs":[ref]})
        m=Model();r=d.answer(self.roots,"overflow","What happens on overflow?",self.profile,p["approval"],m,confirm=True)
        self.assertEqual(r["refs"],[ref]);self.assertFalse(r["answer_verified"])
        self.assertNotIn(str(self.root),m.calls[0][1]["content"])
    def test_stale_review(self):
        p=self.preview();(self.root/"arithmetic.md").write_text("overflow changed")
        class Model:
            profile=self.profile
            def ask(self,*_):raise AssertionError("Stale review invoked model")
        with self.assertRaises(ValueError):d.answer(self.roots,"overflow","What happens on overflow?",self.profile,p["approval"],Model(),confirm=True)
    def test_no_hits(self):
        p=self.preview(q="qzxxunmatchedzzzz")
        class Model:
            profile=self.profile
            def ask(self,*_):raise AssertionError("Empty review invoked model")
        with self.assertRaises(ValueError):d.answer(self.roots,"qzxxunmatchedzzzz","What happens on overflow?",self.profile,p["approval"],Model(),confirm=True)
    def test_unapproved_ref(self):
        p=self.preview()
        class Model:
            profile=self.profile
            def ask(self,*_,**__):return '{"status":"grounded","answer":"Invented","refs":["not-a-source"]}'
        with self.assertRaises(ValueError):d.answer(self.roots,"overflow","What happens on overflow?",self.profile,p["approval"],Model(),confirm=True)

class RealTransport(unittest.TestCase):
    setUp=Search.setUp
    def test_loopback_review(self):
        import argparse,http.server,threading,json
        from glimmer_core.cli import LocalModel
        from glimmer_core import context_memory
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*_):pass
            def do_POST(self):
                packet=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.server.packets.append(packet)
                evidence=json.loads(packet["messages"][1]["content"]);ref=evidence["documentation"][0]["ref"]
                response={"status":"grounded","answer":"The checked_add method returns None on overflow.","refs":[ref]}
                body=json.dumps({"choices":[{"finish_reason":"stop","message":{"content":json.dumps(response)}}]}).encode()
                self.send_response(200);self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
        with http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
            server.packets=[];thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                args=argparse.Namespace(endpoint=f"http://127.0.0.1:{server.server_port}",model="fixture",context=32768,max_tokens=1024,reasoning=False,auth_env=None,seconds=15,calls=1)
                profile=context_memory.validated_profile(args)
                p=d.preview(self.roots,"overflow","What happens on overflow?",profile,confirm=True)
                self.assertEqual(server.packets,[])
                r=d.answer(self.roots,"overflow","What happens on overflow?",profile,p["approval"],LocalModel(args),confirm=True)
                self.assertEqual(r["status"],"grounded")
                self.assertEqual(len(server.packets),1)
                self.assertNotIn(str(self.root),json.dumps(server.packets[0]))
                self.assertIn("checked_add",server.packets[0]["messages"][1]["content"])
            finally:server.shutdown();thread.join(2)
