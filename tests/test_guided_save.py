import copy
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from glimmer_core import guided_code, guided_save as gs, languages, project_patch

def phase(name, code=0, timeout=False, incomplete=False):
    return {"phase": name,"returncode": code,"timeout": timeout,"output_incomplete": incomplete}

def raw(obj):
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")

def result(status="user_cases_pass", lang="python", source="print(17)\n"):
    digest = guided_code.sha_text(source)
    mode = {"user_cases_pass":"test","compile_only_pass":"compile","unverified_draft":"none"}[status]
    receipt = {"attempt":1,"status":{"user_cases_pass":"tests_pass","compile_only_pass":"compile_pass","unverified_draft":"unverified_draft"}[status],"source_sha256":digest}
    count = 2 if mode=="test" else 0
    if mode!="none":
        receipt["phase_status"] = [phase("sandbox_preflight"),phase("compile")]
        receipt["cases"] = []
        if mode=="test":
            receipt["phase_status"] += [phase("case_1"),phase("case_2")]
            receipt["cases"] = [{"case":1,"passed":True},{"case":2,"passed":True}]
    obj = {"status":status,"guide_id":lang,"guide_sha256":languages.digest(languages.load_bundle()[lang]),
           "qa_mode":mode,"oracle_cases":count,"oracle_sha256":"a"*64 if count else None,
           "attempts":[receipt],
           "candidate":{"language":lang,"source":source,"explanation":"Fictional candidate.","source_sha256":digest}}
    if status in gs.REASONS:
        obj["reason"] = gs.REASONS[status]
    return obj

class GuidedSave(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=pathlib.Path(self.temp.name)/"project"
        self.root.mkdir()
        (self.root/"src").mkdir()
        self.target=self.root/"src"/"demo.py"
        self.obj=result()
        self.raw=raw(self.obj)
    def tearDown(self):
        self.temp.cleanup()
    def preview(self,data=None,path="src/demo.py",create=True,**kw):
        return gs.preview(self.raw if data is None else data,str(self.root),path,create=create,**kw)
    def apply(self,token,data=None,path="src/demo.py",create=True,**kw):
        return gs.apply(self.raw if data is None else data,str(self.root),path,token,create=create,**kw)
    def test_create_exact_candidate_only(self):
        p=self.preview()
        self.assertFalse(self.target.exists())
        self.assertNotIn("approve_sha",p["file_proposal"])
        self.assertEqual(p["guided_result"]["reported_status"],"user_cases_pass")
        self.assertFalse(p["guided_result"]["qa_independently_verified_by_save"])
        r=self.apply(p["approve_sha"])
        self.assertEqual(self.target.read_bytes(),b"print(17)\n")
        self.assertFalse(r["qa_independently_verified_by_save"])
        self.assertEqual(r["file_receipt"]["status"],"verified_created")
        with self.assertRaises(FileExistsError):self.apply(p["approve_sha"])
    def test_replace_compile_only(self):
        self.target.write_bytes(b"old\n")
        data=raw(result("compile_only_pass"))
        p=self.preview(data,create=False,expected_sha=project_patch.sha(b"old\n"))
        r=self.apply(p["approve_sha"],data,create=False,expected_sha=project_patch.sha(b"old\n"))
        self.assertEqual(r["guided_result"]["reported_status"],"compile_only_pass")
        self.assertEqual(r["guided_result"]["reported_oracle_cases"],0)
        self.assertEqual(self.target.read_bytes(),b"print(17)\n")
    def test_draft_requires_explicit_ack(self):
        data=raw(result("unverified_draft"))
        with self.assertRaises(ValueError):self.preview(data)
        p=self.preview(data,allow_draft=True)
        with self.assertRaises(ValueError):self.apply(p["approve_sha"],data)
        r=self.apply(p["approve_sha"],data,allow_draft=True)
        self.assertEqual(r["guided_result"]["reported_status"],"unverified_draft")
        self.assertFalse(r["qa_independently_verified_by_save"])
    def test_draft_flag_not_accepted_for_pass(self):
        with self.assertRaises(ValueError):self.preview(allow_draft=True)
    def test_raw_result_binding_even_explanation_or_whitespace(self):
        p=self.preview()
        changed=copy.deepcopy(self.obj); changed["candidate"]["explanation"]="Changed note"
        for data in (raw(changed),self.raw+b"\n"):
            with self.assertRaises(ValueError):self.apply(p["approve_sha"],data)
        self.assertFalse(self.target.exists())
    def test_result_hash_mismatch(self):
        changed=copy.deepcopy(self.obj); changed["candidate"]["source"]="print(23)\n"
        with self.assertRaises(ValueError):self.preview(raw(changed))
        changed["candidate"]["source_sha256"]=guided_code.sha_text(changed["candidate"]["source"])
        with self.assertRaises(ValueError):self.preview(raw(changed))
    def test_reject_incomplete_unknown_extra_duplicate(self):
        changed=copy.deepcopy(self.obj); changed["status"]="incomplete"
        for data in (raw(changed),self.raw[:-1],b'{"status":"user_cases_pass","status":"unverified_draft"}',
                     raw(dict(self.obj,extra="not allowed")),b" "*300001):
            with self.assertRaises((ValueError,TypeError)):self.preview(data)
        self.assertFalse(self.target.exists())
    def test_qa_claim_scope_inconsistent(self):
        for change in (
                {"qa_mode":"none"}, {"oracle_cases":0}, {"oracle_cases":True},
                {"oracle_sha256":None},{"oracle_cases":3},{"guide_sha256":"0"*64}):
            with self.assertRaises(ValueError):self.preview(raw(dict(self.obj,**change)))
        for key,value in (("timeout",True),("returncode",1),("output_incomplete",True)):
            changed=copy.deepcopy(self.obj);changed["attempts"][0]["phase_status"][-1][key]=value
            with self.assertRaises(ValueError):self.preview(raw(changed))
        changed=copy.deepcopy(self.obj);changed["attempts"][0]["cases"][1]["passed"]=False
        with self.assertRaises(ValueError):self.preview(raw(changed))
    def test_repair_and_invalid_attempt_shape(self):
        previous={"attempt":1,"status":"test_failure_or_infrastructure_failure","source_sha256":"b"*64,
                  "cases":[{"case":1,"passed":False},{"case":2,"passed":True}],
                  "phase_status":[phase("sandbox_preflight"),phase("compile"),phase("case_1"),phase("case_2")]}
        changed=copy.deepcopy(self.obj);changed["attempts"][0]["attempt"]=2
        changed["attempts"].insert(0,previous)
        p=self.preview(raw(changed));self.assertEqual(p["guided_result"]["attempts"],2)
        changed["attempts"][0]["source_sha256"]=self.obj["candidate"]["source_sha256"]
        with self.assertRaises(ValueError):self.preview(raw(changed))
        changed["attempts"][0]={"attempt":1,"status":"invalid_model_proposal"}
        self.assertEqual(self.preview(raw(changed))["guided_result"]["attempts"],2)
        changed["attempts"][0]["extra"]=1
        with self.assertRaises(ValueError):self.preview(raw(changed))
    def test_language_scope_and_neutral_draft(self):
        with self.assertRaises(ValueError):self.preview(path="src/demo.rs")
        data=raw(result("unverified_draft","blood","fn fictional() {}\n"))
        p=self.preview(data,path="src/demo.txt",allow_draft=True)
        self.assertEqual(p["guided_result"]["guide_id"],"blood")
        with self.assertRaises(ValueError):self.preview(data,path="src/demo.py",allow_draft=True)
    def test_scope_and_stale_target(self):
        p=self.preview()
        with self.assertRaises(ValueError):self.apply(p["approve_sha"],path="src/other.py")
        self.target.write_bytes(b"external\n")
        with self.assertRaises(FileExistsError):self.apply(p["approve_sha"])
        self.assertEqual(self.target.read_bytes(),b"external\n")
    def test_underlying_patch_revalidates(self):
        self.target.write_bytes(b"old\n")
        p=self.preview(create=False)
        old_apply=project_patch.apply
        def intervening(*args,**kw):
            self.target.write_bytes(b"external\n")
            return old_apply(*args,**kw)
        with patch.object(project_patch,"apply",side_effect=intervening):
            with self.assertRaises(ValueError):self.apply(p["approve_sha"],create=False)
        self.assertEqual(self.target.read_bytes(),b"external\n")
    def test_never_invoke_model_or_qa(self):
        p=self.preview()
        with patch.object(guided_code,"workflow",side_effect=AssertionError("must not run")),patch.object(guided_code.code_qa,"run",side_effect=AssertionError("must not run")):
            self.apply(p["approve_sha"])
    def test_actual_producer_schema_with_mock_model_and_oracle(self):
        registry=languages.Registry(pathlib.Path(self.temp.name)/"registry")
        registry.initialize()
        guide_sha=registry.enable("python")["sha256"]
        class Model:
            def ask(self,messages,effort):
                return json.dumps({"language":"python","source":"print(6)\n","explanation":"Fictional candidate."})
        def runner(spec, **ignored):
            return {"status":"tests_pass","source_sha256":guided_code.sha_text(spec["source"]),
                    "steps":[dict(phase("sandbox_preflight"),output=""),dict(phase("compile"),output=""),
                             dict(phase("case_1"),output="6\n")],
                    "cases":[{"case":1,"passed":True}]}
        produced, rc=guided_code.workflow(Model(),registry,"python",guide_sha,
                            {"objective":"Fictional transform","cases":[{"stdin":"3\n","expected_stdout":"6\n"}]},
                            qa_mode="test",approve_qa=True,qa_runner=runner)
        self.assertEqual(rc,0)
        data=raw(produced)
        p=self.preview(data)
        self.apply(p["approve_sha"],data)
        self.assertEqual(self.target.read_bytes(),b"print(6)\n")
    def test_actual_cli_separate_approval(self):
        command=[sys.executable,"-m","glimmer_core.guided_save"]
        args=["--root",str(self.root),"--file","src/demo.py","--create"]
        p=subprocess.run(command+["preview"]+args,input=self.raw,capture_output=True,check=True)
        proof=json.loads(p.stdout)
        self.assertFalse(self.target.exists())
        wrong=subprocess.run(command+["apply"]+args,input=self.raw,capture_output=True)
        self.assertEqual(wrong.returncode,2)
        r=subprocess.run(command+["apply"]+args+["--approve-sha",proof["approve_sha"]],input=self.raw,capture_output=True,check=True)
        self.assertEqual(json.loads(r.stdout)["status"],"verified_file_saved")
        self.assertEqual(self.target.read_bytes(),b"print(17)\n")
    def test_secret_source_and_explanation(self):
        secret="password"+"="+"FAKEVALUE123"
        for obj in (result(source=secret+"\n"),dict(self.obj,candidate=dict(self.obj["candidate"],explanation=secret))):
            with self.assertRaises(ValueError):self.preview(raw(obj))

if __name__=="__main__":unittest.main()
