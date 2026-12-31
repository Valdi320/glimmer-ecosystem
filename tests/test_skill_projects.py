import copy,hashlib,pathlib,tempfile,unittest
from unittest.mock import patch
from glimmer_core import adopted_skills as a,code_qa

META={"id":"project-lab","name":"Project laboratory","version":"1","aliases":["project"],"purpose":"Check project files","guide":"Reference guide","sources":["https://example.com/"]}
OP={"argv":["check","--offline"],"extension":".blood","description":"Check project","smoke_input":"source","smoke_output":"ok\n",
    "project":{"input_path":"src/main.blood","files":{"package.blood":"manifest","src/lib.blood":"library"}}}
def manifest(binary,sha,bundle=None):
    runtime={"executable":str(binary),"sha256":sha,"operations":{"check-project":copy.deepcopy(OP)}}
    if bundle is not None:runtime["bundle"]=bundle
    return META|{"runtime":runtime}
def phase(output,**kw):
    return {"ok":True,"returncode":0,"timeout":False,"output_incomplete":False,"output":output}|kw
class ProjectSkills(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.bundle=self.root/"bundle";self.bundle.mkdir()
        self.exe=self.bundle/"compiler";self.exe.write_bytes(b"synthetic executable");self.exe.chmod(0o700)
        (self.bundle/"std.dat").write_bytes(b"standard library")
        self.sha=hashlib.sha256(self.exe.read_bytes()).hexdigest()
        h=hashlib.sha256()
        for p in sorted(self.bundle.iterdir()):h.update(p.name.encode()+b"\0"+hashlib.sha256(p.read_bytes()).digest())
        self.m=manifest(self.exe,self.sha,{"root":str(self.bundle),"entry":"compiler","tree_sha256":h.hexdigest()})
    def test_exact_project_template_and_bundle(self):
        def runner(work,args,**kw):
            self.assertEqual(kw["adopted_bundle"],self.bundle)
            self.assertNotIn("writable",kw)
            if kw["label"]=="skill-preflight":return phase("GLIMMER_SANDBOX_OK")
            self.assertEqual(args,["/opt/adopted-bundle/compiler","check","--offline"])
            self.assertEqual((work/"src/main.blood").read_text(),"source")
            self.assertEqual((work/"package.blood").read_text(),"manifest")
            self.assertEqual((work/"src/lib.blood").read_text(),"library")
            return phase("ok\n")
        with patch.object(code_qa,"check_dependencies"):
            r=a.invoke(self.m,"check-project","source",runner=runner)
        self.assertTrue(r["ok"])
    def test_invalid_project_paths(self):
        for project in ({"input_path":"../x.blood","files":{}},{"input_path":"src/main.blood","files":{"src/main.blood":"x"}},
                        {"input_path":"src/main.blood","files":{"src":"x"}},{"input_path":"x.blood","files":{".env":"x"}},
                        {"input_path":"x.rs","files":{}},{"input_path":"x.blood","files":{"a/../../x":"x"}},
                        {"input_path":"x.blood","files":{"a":"x","a/b":"y"}}):
            m=copy.deepcopy(self.m);m["runtime"]["operations"]["check-project"]["project"]=project
            with self.subTest(project=project),self.assertRaises(ValueError):a.validate(m)
    def test_mutated_bundle(self):
        (self.bundle/"std.dat").write_text("different")
        with self.assertRaises(ValueError):a.observed_binary(self.m)
    def test_mutated_template_refused(self):
        def runner(work,args,**kw):
            if kw["label"]=="skill-preflight":return phase("GLIMMER_SANDBOX_OK")
            (work/"package.blood").write_text("changed")
            return phase("ok\n")
        with patch.object(code_qa,"check_dependencies"),self.assertRaises(ValueError):
            a.invoke(self.m,"check-project","source",runner=runner)
    def test_no_project_no_placeholder_refuses(self):
        m=copy.deepcopy(self.m);m["runtime"]["operations"]["check-project"].pop("project")
        with self.assertRaises(ValueError):a.validate(m)
    def test_bundle_cannot_pin_wrong_entry(self):
        m=copy.deepcopy(self.m);m["runtime"]["bundle"]["entry"]="std.dat"
        with self.assertRaises(ValueError):a.validate(m)
