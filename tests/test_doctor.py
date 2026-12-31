import argparse
import contextlib
import io
import json
import os
import pathlib
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from glimmer_core import doctor as d, code_qa

def args(**kw):
    values=dict(engine=None,model=None,draft=None,rust_toolchain=None,zig_toolchain=None,
                solver=None,resources=None,index=0,loopback_host="127.0.0.1",loopback_port=None)
    values.update(kw)
    return argparse.Namespace(**values)

def entries(report):
    return {x["id"]:x for x in report["comprobaciones"]}

class Doctor(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=pathlib.Path(self.temp.name)
    def tearDown(self):
        self.temp.cleanup()
    def file(self,name,mode=0o600):
        p=self.root/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text("fictional fixture; never execute")
        p.chmod(mode)
        return str(p)
    def test_default_no_external_calls_or_path_discovery(self):
        with patch.object(d.subprocess,"run",side_effect=AssertionError("must not spawn")), \
             patch.object(d.socket,"socket",side_effect=AssertionError("must not connect")), \
             patch.object(d.runtime,"trusted_file",side_effect=AssertionError("must not discover")):
            r=d.report(args())
        self.assertFalse(r["compatibilidad_certificada"])
        e=entries(r)
        for key in ("engine","model","draft","rust","zig","solver","resources","endpoint","sandbox"):
            self.assertEqual(e[key]["estado"],d.UNKNOWN)
        self.assertEqual(sum(r["resumen"].values()),len(e))
    def test_present_absent_nonexec_on_fixed_path(self):
        self.file("tool",0o700);self.file("data")
        with patch.object(d,"SYSTEM",self.root):
            self.assertEqual(d.system_binary("tool"),d.AVAILABLE)
            self.assertEqual(d.system_binary("missing"),d.ABSENT)
            self.assertEqual(d.system_binary("data"),d.UNKNOWN)
    def test_explicit_engine_model_solver_never_execute_or_echo_paths(self):
        e=self.file("llama-server",0o700)
        model=self.file("private-fixture.gguf")
        solver=self.file("solver",0o700)
        with patch.object(d.subprocess,"run",side_effect=AssertionError("no exec")):
            r=d.report(args(engine=e,model=model,solver=solver))
        self.assertNotIn(str(self.root),json.dumps(r))
        for key in ("engine","model","solver"):
            self.assertEqual(entries(r)[key]["estado"],d.AVAILABLE)
        self.assertFalse(r["compatibilidad_certificada"])
    def test_invalid_missing_path_and_extension(self):
        e=entries(d.report(args(engine=self.file("wrong",0o700),model=self.file("bad.txt"),draft=str(self.root/"missing.gguf"),solver="../hidden")))
        self.assertEqual(e["engine"]["estado"],d.UNKNOWN)
        self.assertEqual(e["model"]["estado"],d.UNKNOWN)
        self.assertEqual(e["draft"]["estado"],d.ABSENT)
        self.assertEqual(e["solver"]["estado"],d.UNKNOWN)
    def test_symlink_loop_no_private_exception(self):
        p=self.root/"private-name"
        p.symlink_to(p)
        r=d.report(args(engine=str(p)))
        self.assertEqual(entries(r)["engine"]["estado"],d.UNKNOWN)
        self.assertNotIn("private-name",json.dumps(r))
    def test_recognized_toolchain_layout_not_execution(self):
        rt="1.101.0-x86_64-unknown-linux-gnu"
        z="zig-"+os.uname().machine+"-linux-0.17.1"
        self.file(rt+"/bin/rustc",0o700);(self.root/rt/"lib/rustlib").mkdir(parents=True)
        self.file(z+"/zig",0o700)
        for path in ("lib/std","lib/libc","lib/libcxx"):
            (self.root/z/path).mkdir(parents=True)
        with patch.object(d.subprocess,"run",side_effect=AssertionError("no exec")):
            e=entries(d.report(args(rust_toolchain=str(self.root/rt),zig_toolchain=str(self.root/z))))
        self.assertEqual(e["rust"]["estado"],d.AVAILABLE)
        self.assertEqual(e["zig"]["estado"],d.AVAILABLE)
    def test_resource_explicit_sanitized_child(self):
        output={"available_kib":2048,"swap_used_kib":1024,"free_mib":2048,"utilization":3,"blocked_process":False}
        with patch.object(d,"system_binary",return_value=d.AVAILABLE),patch.object(d.subprocess,"run",return_value=argparse.Namespace(stdout=json.dumps(output).encode())) as run:
            check=d.resources("cuda",2)
        self.assertEqual(check["datos"]["vram_libre_mib"],2048)
        self.assertEqual(check["datos"]["ram_disponible_mib"],2)
        argv=run.call_args.args[0]
        self.assertEqual(argv[-5:],["inspect","--backend","cuda","--index","2"])
        self.assertEqual(run.call_args.kwargs["env"],{"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"})
        self.assertEqual(run.call_args.kwargs["timeout"],8)
        self.assertEqual(run.call_args.kwargs["stdin"],subprocess.DEVNULL)
    def test_unavailable_cuda_monitor_no_child(self):
        with patch.object(d,"system_binary",return_value=d.ABSENT),patch.object(d.subprocess,"run",side_effect=AssertionError("no child")):
            self.assertEqual(d.resources("cuda",0)["estado"],d.ABSENT)
    def test_bad_resource_output_timeout(self):
        for packet in (b"{}",b"not JSON",b'{"available_kib":1,"available_kib":2}',b"x"*16385):
            with patch.object(d.subprocess,"run",return_value=argparse.Namespace(stdout=packet)):
                self.assertEqual(d.resources("cpu",0)["estado"],d.UNKNOWN)
        with patch.object(d.subprocess,"run",side_effect=subprocess.TimeoutExpired("private-path",8)):
            self.assertNotIn("private-path",json.dumps(d.resources("cpu",0)))
    def test_endpoint_probe_no_payload(self):
        client=MagicMock()
        client.__enter__.return_value=client
        with patch.object(d.socket,"socket",return_value=client) as factory:
            d.endpoint_probe("127.0.0.1",12345)
        factory.assert_called_once_with(socket.AF_INET,socket.SOCK_STREAM)
        client.connect.assert_called_once_with(("127.0.0.1",12345))
        client.settimeout.assert_called_once_with(1.0)
        client.send.assert_not_called()
        client.sendall.assert_not_called()
        client.recv.assert_not_called()
    def test_reject_remote_without_socket(self):
        for host,port in (("example.invalid",12345),("localhost",12345),("127.0.0.1",80),("::1",65536)):
            with patch.object(d.socket,"socket",side_effect=AssertionError("must not connect")),self.assertRaises(ValueError):
                d.endpoint_probe(host,port)
    def test_endpoint_reports_refused_or_unknown(self):
        for exc,status in ((ConnectionRefusedError("private"),d.ABSENT),(TimeoutError("private"),d.UNKNOWN)):
            with patch.object(d,"endpoint_probe",side_effect=exc):
                report=d.endpoint("127.0.0.1",12345)
                self.assertEqual(report["estado"],status)
                self.assertNotIn("private",json.dumps(report))
    def test_cli_json_and_human(self):
        buf=io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(d.main(["--json"]),0)
        self.assertFalse(json.loads(buf.getvalue())["compatibilidad_certificada"])
        buf=io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(d.main([]),0)
        self.assertIn("Diagnóstico Glimmer",buf.getvalue())
    def test_bad_cli_no_private_echo(self):
        buf=io.StringIO()
        with contextlib.redirect_stderr(buf),self.assertRaises(SystemExit):
            d.main(["--resources","private-fixture"])
        self.assertNotIn("private-fixture",buf.getvalue())

if __name__=="__main__":unittest.main()
