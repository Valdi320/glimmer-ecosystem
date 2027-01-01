import hashlib,json,os,pathlib,shutil,tempfile,unittest
from unittest.mock import patch
from glimmer_core import vendored_cargo as v

class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name)/"project";self.root.mkdir()
        self.put("Cargo.toml",'[package]\nname="sample"\nversion="0.1.0"\nedition="2021"\n[dependencies]\nexample="1"\n')
        self.put("Cargo.lock",'version=4\n[[package]]\nname="sample"\nversion="0.1.0"\ndependencies=["example"]\n[[package]]\nname="example"\nversion="1.0.0"\nsource="'+v.REGISTRY+'"\nchecksum="'+"a"*64+'"\n')
        self.put(".cargo/config.toml",'[source.crates-io]\nreplace-with="vendored-sources"\n[source.vendored-sources]\ndirectory="vendor"\n')
        self.put("src/lib.rs","pub fn twice(x:i32)->i32{x*2}\n")
        self.put("vendor/example/Cargo.toml",'[package]\nname="example"\nversion="1.0.0"\nedition="2021"\n')
        self.put("vendor/example/src/lib.rs","pub fn one()->i32{1}")
        self.checksum()
        self.req={"root":str(self.root),"image_sha256":"b"*64,"suite":"lib","seconds":30}
    def put(self,rel,value):
        p=self.root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(value)
    def checksum(self):
        crate=self.root/"vendor/example";h={p.relative_to(crate).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in crate.rglob("*") if p.is_file() and p.name!=".cargo-checksum.json"}
        self.put("vendor/example/.cargo-checksum.json",json.dumps({"files":h,"package":"a"*64}))
    def preview(self,req=None):return v.preview(self.req if req is None else req)
    def test_preview(self):
        with patch.object(v,"container_run") as call:
            r=self.preview();call.assert_not_called();self.assertEqual(r["vendored_crates"],1);self.assertFalse(r["execution_performed"])
    def test_review_changed(self):
        a=self.preview()["approval"];self.put("src/lib.rs","fn different(){}")
        with self.assertRaises(ValueError):v.run(self.req,a,confirm=True)
    def test_no_confirmation(self):
        with self.assertRaises(ValueError):v.run(self.req,self.preview()["approval"])
    def test_source_option_pin(self):
        a=self.preview()["approval"]
        for override in ({"suite":"tests"},{"seconds":50},{"image_sha256":"c"*64}):
            with self.subTest(override=override),self.assertRaises(ValueError):v.run(self.req|override,a,confirm=True)
    def test_reject_arbitrary_suite(self):
        with self.assertRaises(ValueError):self.preview(self.req|{"suite":"--all"})
    def test_symlink(self):
        (self.root/"src/alias.rs").symlink_to(self.root/"src/lib.rs")
        with self.assertRaises(ValueError):self.preview()
    def test_hardlink(self):
        os.link(self.root/"src/lib.rs",self.root/"src/alias.rs")
        with self.assertRaises(ValueError):self.preview()
    def test_unknown_file(self):
        self.put("README.md","not part of reviewed snapshot")
        with self.assertRaises(ValueError):self.preview()
    def test_bad_vendor(self):
        self.put("vendor/example/src/lib.rs","changed")
        with self.assertRaises(ValueError):self.preview()
    def test_vendor_extra_file(self):
        self.put("vendor/example/untracked","extra")
        with self.assertRaises(ValueError):self.preview()
    def test_lock_mismatch(self):
        self.put("Cargo.lock",(self.root/"Cargo.lock").read_text().replace("a"*64,"9"*64))
        with self.assertRaises(ValueError):self.preview()
    def test_path_dep(self):
        self.put("Cargo.toml",(self.root/"Cargo.toml").read_text().replace('example="1"','example={path="/tmp/elsewhere"}'))
        with self.assertRaises(ValueError):self.preview()
    def test_git_dep(self):
        self.put("Cargo.toml",(self.root/"Cargo.toml").read_text().replace('example="1"','example={git="https://example.invalid"}'))
        with self.assertRaises(ValueError):self.preview()
    def test_unexpected_config(self):
        self.put(".cargo/config.toml",(self.root/".cargo/config.toml").read_text()+"\n[build]\nrustc-wrapper='unknown'\n")
        with self.assertRaises(ValueError):self.preview()
    def test_root_build_script(self):
        self.put("build.rs","fn main(){}")
        with self.assertRaises(ValueError):self.preview()
    def test_source_changed_during(self):
        def runner(*_):
            self.put("src/lib.rs","fn drift(){}")
            return 0,passed()
        with patch.object(v,"container_run",runner),self.assertRaises(ValueError):v.run(self.req,self.preview()["approval"],confirm=True)
    def test_copy_only_and_status(self):
        origin=(self.root/"src/lib.rs").read_bytes()
        def runner(w,snapshot,review):
            self.assertNotEqual(snapshot,self.root);self.assertEqual((snapshot/"src/lib.rs").read_bytes(),origin)
            return 0,passed()
        with patch.object(v,"container_run",runner):
            r=v.run(self.req,self.preview()["approval"],confirm=True)
        self.assertEqual(r["status"],"tests_reported_pass");self.assertFalse(r["independent_test_attestation"]);self.assertEqual((self.root/"src/lib.rs").read_bytes(),origin)

def passed():
    return "GLIMMER_CONTAINER_PREFLIGHT_OK\nrustc 1.99.1\ntest result: ok. 2 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s\nGLIMMER_DIAG_BEGIN\n"

class Output(unittest.TestCase):
    def test_pass(self):self.assertEqual(v.classify(0,passed())["reported_passed"],2)
    def test_rc_failure(self):self.assertEqual(v.classify(1,passed())["status"],"failed_or_unconfirmed")
    def test_no_tests(self):self.assertEqual(v.classify(0,passed().replace("2 passed","0 passed"))["status"],"failed_or_unconfirmed")
    def test_ignored(self):self.assertEqual(v.classify(0,passed().replace("0 ignored","1 ignored"))["status"],"failed_or_unconfirmed")
    def test_filtered(self):self.assertEqual(v.classify(0,passed().replace("0 filtered","1 filtered"))["status"],"failed_or_unconfirmed")
    def test_preflight_missing(self):
        with self.assertRaises(ValueError):v.classify(0,passed().replace("GLIMMER_CONTAINER_PREFLIGHT_OK",""))
    def test_marker_missing(self):
        with self.assertRaises(ValueError):v.classify(0,passed().replace("GLIMMER_DIAG_BEGIN",""))
    def test_inspection_missing_bind(self):
        with self.assertRaises(ValueError):v.inspected([{"HostConfig":{},"Config":{},"Mounts":[]}],pathlib.Path("/tmp/fixture"))
    def test_host_namespace(self):
        with self.assertRaises(ValueError):v.inspected([{"HostConfig":{"NetworkMode":"none","ReadonlyRootfs":True,"Privileged":False,"PidMode":"host"},"Config":{"User":"65534:65534"},"Mounts":[{"Type":"bind","Source":"/tmp/fixture","Destination":"/snapshot","RW":False}]}],pathlib.Path("/tmp/fixture"))

@unittest.skipUnless(os.environ.get("GLIMMER_VENDOR_CARGO_REAL")=="1","Explicit real rootless local Podman fixture")
class Real(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name)/"project"
        src=pathlib.Path(os.environ["GLIMMER_VENDOR_CARGO_FIXTURE"]);shutil.copytree(src,self.root)
        self.req={"root":str(self.root),"image_sha256":os.environ["GLIMMER_VENDOR_CARGO_IMAGE"],"suite":"lib","seconds":60}
    def exercise(self,req):
        return v.run(req,v.preview(req)["approval"],confirm=True)
    def test_real_good(self):
        r=self.exercise(self.req);self.assertEqual(r["status"],"tests_reported_pass",r);self.assertGreaterEqual(r["reported_passed"],2)
    def test_real_tests(self):
        r=self.exercise(self.req|{"suite":"tests"});self.assertEqual(r["status"],"tests_reported_pass",r)
    def test_real_mutant(self):
        f=self.root/"src/lib.rs";f.write_text(f.read_text().replace("x*2","x+1"))
        r=self.exercise(self.req);self.assertEqual(r["status"],"failed_or_unconfirmed",r);self.assertGreaterEqual(r["reported_failed"],1)
    def test_real_vendor_corrupted(self):
        f=self.root/"vendor/itoa/src/lib.rs";f.write_bytes(f.read_bytes()+b"\n")
        with self.assertRaises(ValueError):v.preview(self.req)
