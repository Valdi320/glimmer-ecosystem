import hashlib,os,pathlib,tempfile,unittest
from glimmer_core import adopted_skills as a,runtime_bundle
from test_skill_artifact import tok

SOURCE='#![forbid(unsafe_code)]\nuse rattlib::{rects_touch, App, Color, Key, Rect};\nfn main() {\n    let mut app = App::new("coins", 320, 180);\n    let mut x = 20.0f32;\n    let coin = Rect::new(200.0, 80.0, 16.0, 16.0);\n    let mut score = 0;\n    while app.next() {\n        if app.down(Key::Right) { x += 120.0 * app.dt(); }\n        if app.down(Key::Left) { x -= 120.0 * app.dt(); }\n        x = x.max(0.0).min(304.0);\n        if score == 0 && rects_touch(Rect::new(x, 80.0, 16.0, 16.0), coin) { score += 1; }\n        app.clear(Color::DARK_BLUE);\n        if score == 0 { app.name("coin").rect(200, 80, 16, 16, Color::YELLOW); }\n        app.name("player").rect(x as i32, 80, 16, 16, Color::CYAN);\n        app.name("score").text(8, 8, 2, Color::WHITE, &format!("SCORE {}", score));\n        app.state_i("score", score);\n        app.state_f("x", x);\n        app.check(x >= 0.0 && x <= 304.0, "player remains within screen");\n        app.check(score <= 1, "coin cannot be counted twice");\n    }\n}\n'

QUIET="state frame=120 score=0 x=20.000\nscreen frame=120 width=320 height=180 named=3 unnamed=0\nsee frame=120 name=coin kind=rect screen=200,80 size=16x16 visible=100%\nsee frame=120 name=player kind=rect screen=20,80 size=16x16 visible=100%\nsee frame=120 name=score kind=text screen=8,8 size=82x14 visible=100% text=\"SCORE 0\"\ndone frames=120 checks=2 expects=0 failed=0 warnings=0 pixels=2a7dffa5\n"
MOVE="screen frame=1 width=320 height=180 named=3 unnamed=0\nsee frame=1 name=coin kind=rect screen=200,80 size=16x16 visible=100%\nsee frame=1 name=player kind=rect screen=20,80 size=16x16 visible=100%\nsee frame=1 name=score kind=text screen=8,8 size=82x14 visible=100% text=\"SCORE 0\"\nstate frame=156 score=1 x=210.000\nscreen frame=156 width=320 height=180 named=2 unnamed=0\nsee frame=156 name=player kind=rect screen=210,80 size=16x16 visible=100%\nsee frame=156 name=score kind=text screen=8,8 size=80x14 visible=100% text=\"SCORE 1\"\ndone frames=156 checks=2 expects=0 failed=0 warnings=0 pixels=ada89b5d\n"

@unittest.skipUnless(os.environ.get("GLIMMER_FANG_REAL")=="1","Optional actual Fang/Rattlib runtime bundle")
class FangReal(unittest.TestCase):
    def test_exact_quiet_movement_and_mutant(self):
        root=pathlib.Path(os.environ["GLIMMER_FANG_BUNDLE"]);exe=root/"rattle"
        args=["build","--unproved","--threads","1","--crate-name","example","--output",tok("artifact"),
              "--library-crates","core,os,access,heap,global,alloc,std"]
        deps={"core":"","os":",core","access":",core,os","heap":",core,access,os","global":",core","alloc":",core,global","std":",core,access,alloc,global,heap,os"}
        for k,v in deps.items():args.append(tok("bundle","library/"+k+"/src/lib.rt",k+"=",v))
        args += [tok("bundle","fang/src/lib.rs","fang=",",core,std"),tok("bundle","rattlib/src/lib.rs","rattlib=",",core,std,fang"),tok("input",prefix="example=",suffix=",core,std,fang,rattlib")]
        def operation(script,output):
            return {"argv":args,"extension":".rs","description":"Run deterministic headless scene",
                    "smoke_input":SOURCE,"smoke_output":output,"project":{"input_path":"src/main.rs","files":{"play.txt":script}},
                    "artifact":{"kind":"elf","path":"program","run_script":"play.txt"}}
        m={"id":"fang-demo","name":"FangEngine","version":"pinned","aliases":["FangEngine"],"purpose":"Deterministic headless scene checks","guide":"Explicit fixed text script.",
           "sources":["https://github.com/Amir-BK/FangEngine/tree/1475510e41b26208e5d5d535b9d9da5300956a1b","https://github.com/anthropics/rattle"],
           "runtime":{"executable":str(exe),"sha256":hashlib.sha256(exe.read_bytes()).hexdigest(),"bundle":{"root":str(root),"entry":"rattle","tree_sha256":runtime_bundle.tree_digest(root)},
                      "operations":{"quiet":operation("wait 120\nprint\nlook\n",QUIET),"move":operation("wait 1\nlook\nright 95\nleft 30\nright 30\nprint\nlook\n",MOVE)}}}
        with tempfile.TemporaryDirectory() as d:
            registry=a.Registry(pathlib.Path(d)/"registry");registry.initialize()
            receipt=registry.adopt(m,registry.preview(m)["approval"],confirm=True)
            self.assertEqual(receipt["exact_smoke"],{"quiet":True,"move":True})
            mutant=registry.run(m["id"],"move",SOURCE.replace("score == 0 && rects_touch","rects_touch"),expected_manifest_sha=receipt["manifest_sha256"],confirm=True)["result"]
            self.assertFalse(mutant["ok"]);self.assertEqual(mutant["returncode"],1);self.assertFalse(mutant["formal_correctness_certified"])
            self.assertIn("state frame=156 score=41 x=210.000",mutant["untrusted_output"])
            self.assertIn("failed=1 warnings=0",mutant["untrusted_output"])
