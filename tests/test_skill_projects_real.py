import hashlib,os,pathlib,tempfile,unittest
from glimmer_core import adopted_skills as a,image_engine

def exercise(self,root,version):
    exe=root/"blood"
    h=hashlib.sha256()
    for name,_ in image_engine.snapshot(root):
        leaf,_=image_engine.file_digest(root/name,image_engine.MAX_ENGINE_BYTES)
        h.update(name.encode()+b"\0"+bytes.fromhex(leaf))
    source='namespace portable_lab\n\npriv fn sum(a: u64, b: u64) -> u64 { a + b }\npub fn main() -> u8 { 0 }\ntest "sum test" { assert sum(2, 3) == 5 }\n'
    template='Package {\n name: "portable_lab"\n version: "0.1.0"\n entry: "portable_lab.main"\n}\n'
    common={"extension":".blood","description":"Check synthetic project","smoke_input":source,
            "project":{"input_path":"main.blood","files":{"package.blood":template}}}
    m={"id":"blood-project-demo","name":"Blood "+version,"version":version,"aliases":["Blood"],"purpose":"Offline check and tests",
       "guide":"Use explicitly typed values and offline project manifest.","sources":["https://github.com/anomalyco/blood/releases/tag/v"+version],
       "runtime":{"executable":str(exe),"sha256":hashlib.sha256(exe.read_bytes()).hexdigest(),
                  "bundle":{"root":str(root),"entry":"blood","tree_sha256":h.hexdigest()},
                  "operations":{"check-project":common|{"argv":["check","--offline"],"smoke_output":"ok: check\n"},
                                "test-project":common|{"argv":["test","--offline","--engine","vm","--trials","8"],
                                "smoke_output":"ok listed=0 picked=1 executed=1 passed=1 failed=0 skipped=0 refused=0\n"}}}}
    with tempfile.TemporaryDirectory() as d:
        r=a.Registry(pathlib.Path(d)/"registry");r.initialize()
        receipt=r.adopt(m,r.preview(m)["approval"],confirm=True)
        self.assertEqual(receipt["exact_smoke"],{"check-project":True,"test-project":True})
        sha=receipt["manifest_sha256"]
        good=r.run(m["id"],"test-project",source,expected_manifest_sha=sha,confirm=True)
        self.assertTrue(good["result"]["ok"]);self.assertIn("passed=1 failed=0",good["result"]["untrusted_output"])
        mutant=r.run(m["id"],"test-project",source.replace("a + b","a - b"),expected_manifest_sha=sha,confirm=True)
        self.assertFalse(mutant["result"]["ok"]);self.assertIn("failed=1",mutant["result"]["untrusted_output"])

@unittest.skipUnless(os.environ.get("GLIMMER_BLOOD_PROJECT_REAL")=="1","Optional actual Blood compiler bundle")
class BloodProject(unittest.TestCase):
    def test_adopt_check_test_and_wrong_result(self):
        exercise(self,pathlib.Path(os.environ["GLIMMER_BLOOD_BUNDLE"]),"0.0.28")

@unittest.skipUnless(os.environ.get("GLIMMER_BLOOD030_PROJECT_REAL")=="1","Optional actual Blood 0.0.30 compiler bundle")
class Blood030Project(unittest.TestCase):
    def test_adopt_check_test_and_wrong_result(self):
        exercise(self,pathlib.Path(os.environ["GLIMMER_BLOOD030_BUNDLE"]),"0.0.30")
