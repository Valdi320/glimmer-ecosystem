import os
import unittest
from glimmer_core import lsp_qa as q
FILES={"main.c":"#include \"math.h\"\nint main(){return square(3);}\n","math.h":"static inline int square(int x){return x*x;}\n"}
BASE={"files":FILES,"file":"main.c","line":1,"character":19,"operation":"definition"}
def response(result):return {"status":"response","result":result}
def loc(uri,start=(0,18),end=(0,24)):
    return {"uri":uri,"range":{"start":{"line":start[0],"character":start[1]},"end":{"line":end[0],"character":end[1]}}}
class Validation(unittest.TestCase):
    def test_explicit(self):self.assertEqual(q.validate(BASE),BASE)
    def test_paths(self):
        for name in ("../a.c","/a.c",".clangd","compile_commands.json","a.txt",".hidden/a.c"):
            with self.subTest(name=name),self.assertRaises(ValueError):q.validate(dict(BASE,files={**FILES,name:"x"}))
    def test_modes(self):
        for op in ("rename","workspace/applyEdit","diagnostics"):
            with self.assertRaises(ValueError):q.validate(dict(BASE,operation=op))
    def test_invalid_position(self):
        for pos in (-1,999,True):
            with self.assertRaises(ValueError):q.validate(dict(BASE,character=pos))
        spec=dict(BASE,files={"main.c":"//😀\n"},line=0,character=3)
        with self.assertRaises(ValueError):q.validate(spec)
        self.assertEqual(q.validate(dict(spec,character=4))["character"],4)
    def test_limits_and_controls(self):
        for src in ("x"*80001,"int x;\r\n","int x;\0"):
            with self.assertRaises(ValueError):q.validate(dict(BASE,files={"main.c":src},line=0,character=0))
    def test_exact_definition(self):
        r=q.normalize(BASE,response([loc("file:///work/math.h")]))
        self.assertEqual(r["status"],"response");self.assertEqual(r["locations"][0]["file"],"math.h")
    def test_filtered_uri(self):
        r=q.normalize(BASE,response([loc("file:///etc/passwd"),loc("file:///work/../math.h"),loc("file:///work/missing.h")]))
        self.assertEqual(r["status"],"unconfirmed_or_outside_scope")
    def test_bad_range(self):
        for a,b in (((0,99),(0,100)),((0,24),(0,18)),((-1,0),(0,1))):
            self.assertEqual(q.normalize(BASE,response(loc("file:///work/math.h",a,b)))["status"],"unconfirmed_or_outside_scope")
    def test_empty_vs_error(self):
        self.assertEqual(q.normalize(BASE,response(None))["status"],"empty_response")
        self.assertEqual(q.normalize(BASE,{"status":"unconfirmed"})["status"],"unconfirmed")
    def test_hover_text_only(self):
        s=dict(BASE,operation="hover")
        self.assertEqual(q.normalize(s,response({"contents":{"kind":"markdown","value":"int square(int x)"}}))["format"],"plain_text")
        self.assertEqual(q.normalize(s,response({"contents":{"command":"execute"}}))["status"],"unconfirmed")
    def test_no_outside_binary(self):
        with self.assertRaises(ValueError):q.trusted_clangd("/usr/bin")

@unittest.skipUnless(os.environ.get("GLIMMER_LSP_REAL_QA")=="1","Explicit real Clangd test opt-in")
class Real(unittest.TestCase):
    def run_lsp(self,s):return q.run(s,clangd=os.environ["GLIMMER_QA_CLANGD"])
    def test_real_definition(self):
        r=self.run_lsp(BASE);self.assertEqual(r["status"],"response",r)
        self.assertEqual(r["locations"][0]["file"],"math.h")
        self.assertEqual(r["locations"][0]["range"]["start"],{"line":0,"character":18})
    def test_real_hover(self):
        r=self.run_lsp(dict(BASE,operation="hover"));self.assertEqual(r["status"],"response",r)
        self.assertIn("square",r["hover_text"]);self.assertIn("int",r["hover_text"])
    def test_real_cpp(self):
        files={"main.cpp":"#include \"shape.hpp\"\nint main(){return Shape::value();}\n","shape.hpp":"struct Shape{static int value(){return 4;}};\n"}
        r=self.run_lsp({"files":files,"file":"main.cpp","line":1,"character":25,"operation":"definition"})
        self.assertEqual(r["status"],"response",r);self.assertEqual(r["locations"][0]["file"],"shape.hpp")
    def test_real_unknown(self):
        s={"files":{"main.c":"int main(){return missing(3);}\n"},"file":"main.c","line":0,"character":19,"operation":"definition"}
        r=self.run_lsp(s);self.assertIn(r["status"],("empty_response","unconfirmed","unconfirmed_or_outside_scope"),r)
    def test_no_diagnostics_claim(self):
        r=self.run_lsp(BASE);self.assertFalse(r["diagnostics_certified"])
if __name__=="__main__":unittest.main()
