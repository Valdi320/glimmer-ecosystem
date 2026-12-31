import hashlib, os, pathlib, tempfile, unittest
from glimmer_core import structural_search as s, project_capabilities as caps
@unittest.skipUnless(os.environ.get("GLIMMER_AST_REAL")=="1","Optional actual AST runtime")
class RealAST(unittest.TestCase):
    def test_ast_real(self):
        path=os.environ["GLIMMER_AST_BINARY"];digest=hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            base=pathlib.Path(d);root=base/"project";root.mkdir();src=root/"src";src.mkdir()
            (src/"a.rs").write_text('fn x() { let s = "😀"; println!("hi"); }\n// println!("decoy");\n')
            (src/"b.rs").write_text('fn y() { println!("other"); }\n')
            (src/"unselected.rs").write_text('fn z() { println!("hidden"); }\n')
            r=caps.Registry(base/"registry");r.initialize();r.grant("ast-read",str(root),"src",["project_read"])
            req={"paths":["a.rs","b.rs"],"language":"rust","pattern":"println!($X)"}
            result=s.search(r,"ast-read",req,binary=path,expected_sha=digest,confirm_trusted_runtime=True)
            self.assertEqual([(m["path"],m["text"]) for m in result["matches"]],[("a.rs",'println!("hi")'),("b.rs",'println!("other")')])
            self.assertEqual(result["matches"][0]["column"],23)
            absent=s.search(r,"ast-read",req|{"pattern":"panic!($X)"},binary=path,expected_sha=digest,confirm_trusted_runtime=True)
            self.assertEqual(absent["observed_match_count"],0)
    def test_multiple_parsers(self):
        path=os.environ["GLIMMER_AST_BINARY"];digest=hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()
        samples={
            "c":("x.c","int main(void) { foo(3); }\n"),
            "cpp":("x.cpp","int main() { foo(3); }\n"),
            "csharp":("x.cs","class C { void M() { foo(3); } }\n"),
            "go":("x.go","package main\nfunc test() { foo(3) }\n"),
            "typescript":("x.ts","function test(): void { foo(3); }\n"),
            "javascript":("x.js","function test() { foo(3); }\n"),
            "python":("x.py","def test():\n    foo(3)\n"),
        }
        with tempfile.TemporaryDirectory() as d:
            base=pathlib.Path(d);root=base/"project";root.mkdir();src=root/"src";src.mkdir()
            r=caps.Registry(base/"registry");r.initialize();r.grant("ast-read",str(root),"src",["project_read"])
            for language,(name,source) in samples.items():
                with self.subTest(language=language):
                    (src/name).write_text(source)
                    req={"paths":[name],"language":language,"pattern":"foo($X);" if language=="c" else "foo($X)"}
                    result=s.search(r,"ast-read",req,binary=path,expected_sha=digest,confirm_trusted_runtime=True)
                    self.assertEqual([m["text"] for m in result["matches"]],["foo(3);" if language=="c" else "foo(3)"])
