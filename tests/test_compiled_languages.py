import copy
import hashlib
import json
import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import code_qa as q,guided_code as g,languages

class FixedCommands(unittest.TestCase):
    def test_exact_c_and_cpp_commands(self):
        zig=pathlib.Path("/tmp/zig-x86_64-linux-0.17.1")
        for lang,frontend in (("c","cc"),("cpp","c++")):
            spec=q.validate({"language":lang,"source":"fiction","mode":"compile"})
            cmd,run=q.commands(spec,None,zig)
            self.assertEqual(cmd[:2],["/opt/zig/zig",frontend])
            self.assertEqual(cmd[-3:],["-c","-o","program.o"])
        spec=q.validate({"language":"cpp","source":"fiction","mode":"test","cases":[{"stdin":"","expected_stdout":""}]})
        with self.assertRaises(RuntimeError):q.commands(spec,None,zig)
    def test_linker_shim_is_fixed_no_shell(self):
        zig=pathlib.Path("/tmp/zig-x86_64-linux-0.17.1")
        rust=pathlib.Path("/tmp/rust")
        spec=q.validate({"language":"rust","source":"fn main() {}","mode":"test","cases":[{"stdin":"","expected_stdout":""}]})
        cmd,_=q.commands(spec,rust,zig)
        self.assertIn("linker=/work/zig-linker",cmd);self.assertIn("linker-flavor=gcc",cmd)
        self.assertIn("os.execv('/opt/zig/zig'",q.ZIG_LINKER)
        self.assertNotIn("/bin/sh",q.ZIG_LINKER)
    def test_explicit_zig_validation(self):
        for path in (".","/tmp","/","/tmp/not-zig",str(pathlib.Path.home())):
            with self.assertRaises(ValueError):q.trusted_zig_toolchain(path)
    def test_zig_mount_readonly_and_limits(self):
        zig=pathlib.Path("/tmp/zig-x86_64-linux-0.17.1")
        cmd=q.isolated_command(pathlib.Path("/tmp/fiction"),"fixture.scope",["/opt/zig/zig","cc"],zig=zig)
        i=cmd.index(str(zig))
        self.assertEqual(cmd[i-1:i+2],["--ro-bind",str(zig),"/opt/zig"])
        self.assertIn("MemoryMax=768M",cmd);self.assertIn("TasksMax=32",cmd)
        self.assertIn("CPUQuota=100%",cmd);self.assertIn("--cpu-list",cmd)
        self.assertIn("/tmp/zig-local",cmd);self.assertIn("/tmp/zig-global",cmd)
        self.assertIn("--unshare-all",cmd)
        compile(q.PREFLIGHT,"<preflight>","exec")
    def test_compile_cap_and_unrelated_toolchain_refused(self):
        spec={"language":"python","source":"print(6)","mode":"compile"}
        for n in (9,21,True):
            with self.assertRaises(ValueError):q.run(spec,compile_seconds=n)
        with self.assertRaises(ValueError):q.run(spec,zig_toolchain="/tmp/zig-x86_64-linux-0.17.1")
    def test_system_linker_missing_fails_closed(self):
        spec=q.validate({"language":"rust","source":"fn main() {}","mode":"test","cases":[{"stdin":"","expected_stdout":""}]})
        with patch.object(pathlib.Path,"is_file",return_value=False):
            with self.assertRaises(RuntimeError):q.commands(spec,pathlib.Path("/tmp/rust"))
class Guided(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.reg=languages.Registry(pathlib.Path(self.temp.name)/"registry");self.reg.initialize()
    def tearDown(self):self.temp.cleanup()
    def fixture(self,language,mode,**opts):
        sha=self.reg.enable(language)["sha256"]
        calls=[];prompts=[]
        class Model:
            def ask(self,messages,effort):
                prompts.append(copy.deepcopy(messages))
                return json.dumps({"language":language,"source":"fictional code","explanation":"fixture"})
        def qa(spec,**kw):
            calls.append((copy.deepcopy(spec),kw))
            result_sha=hashlib.sha256(spec["source"].encode()).hexdigest()
            def step(phase,output=""):
                return {"phase":phase,"returncode":0,"timeout":False,"output_incomplete":False,"output":output}
            steps=[step("sandbox_preflight"),step("compile")]
            cases=[]
            for i,c in enumerate(spec["cases"],1):
                steps.append(step("case_"+str(i),c["expected_stdout"]))
                cases.append({"case":i,"passed":True})
            return {"status":"tests_pass" if cases else "compile_pass","source_sha256":result_sha,"steps":steps,"cases":cases}
        req={"objective":"Fictional objective"}
        if mode=="test":req["cases"]=[{"stdin":"ORACLEINPUT","expected_stdout":"ORACLEOUTPUT"}]
        result,rc=g.workflow(Model(),self.reg,language,sha,req,qa_mode=mode,approve_qa=True,qa_runner=qa,**opts)
        return result,rc,calls,prompts
    def test_c_user_oracle_hidden(self):
        r,rc,calls,prompts=self.fixture("c","test",zig_toolchain="/tmp/zig-x86_64-linux-0.17.1")
        self.assertEqual(rc,0);self.assertEqual(r["status"],"user_cases_pass")
        self.assertEqual(calls[0][0]["cases"][0]["expected_stdout"],"ORACLEOUTPUT")
        self.assertNotIn("ORACLEOUTPUT",str(prompts))
        self.assertEqual(calls[0][1]["compile_seconds"],10)
    def test_cpp_compiles_only_zig(self):
        r,rc,calls,_=self.fixture("cpp","compile",zig_toolchain="/tmp/zig-x86_64-linux-0.17.1")
        self.assertEqual(rc,0);self.assertEqual(r["status"],"compile_only_pass")
        with self.assertRaises(ValueError):self.fixture("cpp","test",zig_toolchain="/tmp/zig-x86_64-linux-0.17.1")
    def test_rust_linked_requires_explicit_and_provides_oracle(self):
        with self.assertRaises(ValueError):self.fixture("rust","test")
        r,rc,calls,prompts=self.fixture("rust","test",rust_toolchain="/tmp/rust",zig_toolchain="/tmp/zig-x86_64-linux-0.17.1",compile_seconds=20)
        self.assertEqual(rc,0);self.assertEqual(r["status"],"user_cases_pass")
        self.assertEqual(calls[0][1]["compile_seconds"],20)
        self.assertNotIn("ORACLEINPUT",str(prompts))
    def test_larger_cap_reserves_monotonic_time(self):
        r,rc,calls,_=self.fixture("rust","test",rust_toolchain="/tmp/rust",zig_toolchain="/tmp/zig-x86_64-linux-0.17.1",compile_seconds=20,seconds=45)
        self.assertEqual(rc,3);self.assertFalse(calls)
    def test_no_qa_without_permission(self):
        sha=self.reg.enable("c")["sha256"]
        with self.assertRaises(ValueError):g.workflow(None,self.reg,"c",sha,{"objective":"Fictional","cases":[{"stdin":"","expected_stdout":""}]},qa_mode="test",approve_qa=False)
@unittest.skipUnless(os.environ.get("GLIMMER_COMPILED_REAL_QA")=="1","Explicit opt-in compiled language sandbox tests.")
class Real(unittest.TestCase):
    def setUp(self):
        self.zig=os.environ.get("GLIMMER_QA_ZIG_TOOLCHAIN")
        if not self.zig:self.skipTest("Explicit Zig release required.")
    def test_c_linked_two_cases_and_error(self):
        source='#include <stdio.h>\nint main(void){int x;if(scanf("%d",&x)!=1)return 1;printf("%d\\n",x*2);return 0;}'
        result=q.run({"language":"c","source":source,"mode":"test","cases":[{"stdin":"3\n","expected_stdout":"6\n"},{"stdin":"5\n","expected_stdout":"10\n"}]},zig_toolchain=self.zig)
        self.assertEqual(result["status"],"tests_pass",result)
        bad=q.run({"language":"c","source":"int bad(void){ return undefined_symbol; }","mode":"compile"},zig_toolchain=self.zig)
        self.assertEqual(bad["status"],"compile_error_or_infrastructure_failure")
        self.assertIn("undeclared",bad["steps"][-1]["output"])
    def test_cpp_compile_and_reject_type_error(self):
        result=q.run({"language":"cpp","source":"int twice(int x){return x*2;}","mode":"compile"},zig_toolchain=self.zig)
        self.assertEqual(result["status"],"compile_pass",result)
        bad=q.run({"language":"cpp","source":"int bad(){return \"invalid\";}","mode":"compile"},zig_toolchain=self.zig)
        self.assertEqual(bad["status"],"compile_error_or_infrastructure_failure")
        self.assertIn("error:",bad["steps"][-1]["output"])
    def test_rust_linked_case(self):
        rust=os.environ.get("GLIMMER_QA_RUST_TOOLCHAIN")
        if not rust:self.skipTest("Explicit Rust toolchain required.")
        source='use std::io; fn main(){let mut s=String::new();io::stdin().read_line(&mut s).unwrap();println!("{}",2*s.trim().parse::<i32>().unwrap());}'
        result=q.run({"language":"rust","source":source,"mode":"test","cases":[{"stdin":"3\n","expected_stdout":"6\n"}]},rust_toolchain=rust,zig_toolchain=self.zig,compile_seconds=20)
        self.assertEqual(result["status"],"tests_pass",result)
if __name__=="__main__":unittest.main()
