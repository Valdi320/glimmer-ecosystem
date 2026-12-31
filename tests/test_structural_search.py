import copy, hashlib, json, pathlib, tempfile, unittest
from unittest.mock import patch
from glimmer_core import structural_search as s, project_capabilities as caps, code_qa

DATA={"paths":["a.rs"],"language":"rust","pattern":"println!($X)"}
SOURCE='fn x() { let s = "😀"; println!("hi"); }\n'
def match(source=SOURCE):
    raw=source.encode(); text='println!("hi")'; start=raw.index(text.encode()); end=start+len(text.encode())
    return {"text":text,"file":"/work/project/a.rs","range":{"byteOffset":{"start":start,"end":end},
            "start":{"line":0,"column":22},"end":{"line":0,"column":36}}}
def phase(output,**kw):
    return {"returncode":0,"timeout":False,"output_incomplete":False,"output":output,"seconds":0.1}|kw
class Structural(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        d=pathlib.Path(self.temp.name);root=d/"project";root.mkdir();self.src=root/"src";self.src.mkdir()
        (self.src/"a.rs").write_text(SOURCE);(self.src/"unselected.rs").write_text(SOURCE)
        self.r=caps.Registry(d/"registry");self.r.initialize();self.r.grant("ast-read",str(root),"src",["project_read"])
    def call(self,data=DATA,*,matches=None,approval=True,mutation=None,outcome=None):
        def runner(work,args,**kw):
            if kw["label"]=="ast-preflight":return phase("GLIMMER_SANDBOX_OK")
            self.assertEqual(args[-1],"/work/project/a.rs");self.assertFalse((work/"project"/"unselected.rs").exists())
            self.assertNotIn("writable",kw)
            if mutation:mutation(work)
            return outcome if outcome is not None else phase(json.dumps([match()] if matches is None else matches))
        with patch.object(s,"trusted",return_value=pathlib.Path("/usr/bin/ast-grep")),patch.object(code_qa,"check_dependencies"):
            return s.search(self.r,"ast-read",data,binary="/usr/bin/ast-grep",expected_sha="a"*64,confirm_trusted_runtime=approval,runner=runner)
    def test_exact_unicode_coordinates(self):
        r=self.call();self.assertEqual(r["matches"][0]["column"],23);self.assertEqual(r["matches"][0]["text"],'println!("hi")');self.assertTrue(r["source_coordinates_verified"])
        self.assertFalse(r["semantic_correctness_certified"])
    def test_no_match_is_not_failure(self):
        r=self.call(outcome=phase("",returncode=1));self.assertEqual(r["observed_match_count"],0)
    def test_bad_text_path_and_offset(self):
        for bad in (match()|{"file":"/work/project/unselected.rs"},match()|{"text":"invented"},
                    match()|{"range":match()["range"]|{"start":{"line":0,"column":21}}},match()|{"range":match()["range"]|{"byteOffset":{"start":1,"end":100}}}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):self.call(matches=[bad])
    def test_truncation_or_error(self):
        for result in (phase("[]",output_incomplete=True),phase("[]",timeout=True),phase("parse error",returncode=2),phase("[]",returncode=0)):
            with self.assertRaises(ValueError):self.call(outcome=result)
    def test_stale_source_or_copy(self):
        with self.assertRaises(ValueError):self.call(mutation=lambda w:(w/"project/a.rs").write_text("changed"))
        with self.assertRaises(ValueError):self.call(mutation=lambda w:(self.src/"a.rs").write_text("changed"))
    def test_invalid_request_and_approval(self):
        for req in (DATA|{"pattern":"a\nb"},DATA|{"paths":["../a.rs"]},DATA|{"language":"python"},DATA|{"paths":["a.rs","a.rs"]}):
            with self.assertRaises(ValueError):self.call(req)
        with self.assertRaises(ValueError):self.call(approval=False)
    def test_revoked_after_runtime(self):
        with self.assertRaises(ValueError):self.call(mutation=lambda w:self.r.revoke("ast-read"))
    def test_duplicate_matches(self):
        with self.assertRaises(ValueError):self.call(matches=[match(),match()])
    def test_duplicate_json_field(self):
        with self.assertRaises(ValueError):self.call(outcome=phase('[{"file":"bad","file":"/work/project/a.rs"}]'))
