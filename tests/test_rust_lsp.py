import os
import pathlib
import unittest
from glimmer_core import rust_lsp as r,lsp_qa,code_qa
from unittest.mock import patch
FILES={"src/lib.rs":"mod util;\npub fn calculate(x: i32) -> i32 { util::twice(x) }\n","src/util.rs":"pub fn twice(x: i32) -> i32 { x * 2 }\n"}
SPEC={"files":FILES,"crate_root":"src/lib.rs","edition":"2021","file":"src/lib.rs","line":1,"character":40,"operation":"definition"}
class RustLSP(unittest.TestCase):
    def test_validate(self):
        self.assertEqual(r.validate(SPEC),SPEC)
        for change in ({"file":"../outside.rs"},{"crate_root":"src/main.rs"},{"operation":"rename"},{"edition":"2015"},{"line":99},{"character":True},{"files":{"../a.rs":"fn f(){}"}},{"files":{"Cargo.toml":"x"}}):
            with self.assertRaises((ValueError,TypeError)):r.validate(SPEC|change)
    def test_utf16(self):
        spec=SPEC|{"files":{"x.rs":"// 😀x"},"crate_root":"x.rs","file":"x.rs","line":0,"character":4}
        with self.assertRaises(ValueError):r.validate(spec)
        self.assertEqual(r.validate(spec|{"character":5})["character"],5)
    def test_definition_scope(self):
        pos={"start":{"line":0,"character":7},"end":{"line":0,"character":12}}
        r0=lsp_qa.normalize(SPEC,{"status":"response","result":[{"uri":"file:///work/src/util.rs","range":pos},{"uri":"file:///etc/passwd","range":pos}]})
        self.assertEqual(r0["locations"],[{"file":"src/util.rs","range":pos}])
        self.assertNotEqual(lsp_qa.normalize(SPEC,{"status":"response","result":{"uri":"file:///etc/passwd","range":pos}})["status"],"response")
    def test_mounts_and_affinity(self):
        cmd=code_qa.isolated_command(pathlib.Path("/tmp/fiction"),"fixture.scope",["/usr/bin/python3"],rust="/fiction/rust",rust_analyzer="/fiction/rust-analyzer")
        self.assertIn("--unshare-all",cmd);self.assertIn("/usr/bin/taskset",cmd)
        i=cmd.index("/opt/rust-analyzer");self.assertEqual(cmd[i-2:i+1],["--ro-bind","/fiction/rust-analyzer","/opt/rust-analyzer"])
        self.assertIn("CARGO_NET_OFFLINE",cmd);self.assertIn("TasksMax=32",cmd)
        plain=code_qa.isolated_command(pathlib.Path("/tmp/fiction"),"fixture.scope",["/usr/bin/python3"])
        self.assertNotIn("/opt/rust-analyzer",plain)
    def test_invalid_tool(self):
        for path in ("/", "relative/rust-analyzer", "/fake/rustc"):
            with self.assertRaises(ValueError):r.trusted_analyzer(path)
if __name__=="__main__":unittest.main()
