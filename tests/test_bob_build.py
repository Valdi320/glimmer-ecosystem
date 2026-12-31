import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from glimmer_core import bob_build as b,bob_asset,code_qa
from test_bob_asset import triangle_glb,METRICS,receipt

class BobBuild(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name);self.candidate=self.root/"candidate.glb";self.final=self.root/"final.glb"
    def build(self,script="thing = box(1,2,3)",*,approval=True,mutation=None):
        def runner(work,args,**kw):
            label=kw["label"]
            if label=="bob-preflight":return receipt("GLIMMER_SANDBOX_OK")
            if label=="bob-version":return receipt("bob 1.4")
            if label=="bob-eval":
                if mutation:return mutation(work)
                (work/"candidate.glb").write_bytes(triangle_glb())
                return receipt("OK")
            if label=="bob-inspect":return receipt(json.dumps(METRICS))
            self.fail(label)
        with patch.object(bob_asset,"trusted_bob",return_value="/fiction/bob"),patch.object(code_qa,"check_dependencies"):
            return b.build(script,bob="dummy",candidate=str(self.candidate),confirm_trusted_runtime=approval,confirm_create_candidate=approval,runner=runner)
    def test_candidate(self):
        r=self.build();self.assertEqual(r["status"],"verified_candidate_created");self.assertFalse(r["production_assets_replaced"]);self.assertEqual(self.candidate.read_bytes(),triangle_glb())
        self.assertFalse(r["visual_quality_certified"]);self.assertEqual(r["mesh_inspection"]["parts"][0]["boundary_edges"],3)
    def test_refused_eval(self):
        with self.assertRaises(b.EvaluationRejected) as cm:self.build(mutation=lambda work:receipt("parse error",returncode=1))
        self.assertEqual(cm.exception.diagnostic,"parse error")
        self.assertFalse(self.candidate.exists())
    def test_candidate_no_overwrite(self):
        self.candidate.write_bytes(b"original")
        with self.assertRaises((ValueError,OSError)):self.build()
        self.assertEqual(self.candidate.read_bytes(),b"original")
    def test_consent_and_script(self):
        with self.assertRaises(ValueError):self.build(approval=False)
        with self.assertRaises(ValueError):self.build(script=" ")
        self.assertFalse(self.candidate.exists())
    def test_invalid_output(self):
        def mutate(work):
            (work/"candidate.glb").write_bytes(triangle_glb(True));return receipt("OK")
        with self.assertRaises(ValueError):self.build(mutation=mutate)
        self.assertFalse(self.candidate.exists())
    def test_export(self):
        d=self.build();digest=d["candidate_sha256"]
        prev=b.preview_export(str(self.candidate),str(self.final),digest)
        self.assertFalse(self.final.exists())
        with self.assertRaises(ValueError):b.export(str(self.candidate),str(self.final),digest,"0"*64,confirm_create=True)
        with self.assertRaises(ValueError):b.export(str(self.candidate),str(self.final),digest,prev["approve_sha"],confirm_create=False)
        final=b.export(str(self.candidate),str(self.final),digest,prev["approve_sha"],confirm_create=True)
        self.assertEqual(final["status"],"verified_export_created");self.assertEqual(self.final.read_bytes(),self.candidate.read_bytes())
        with self.assertRaises((ValueError,OSError)):b.export(str(self.candidate),str(self.final),digest,prev["approve_sha"],confirm_create=True)
    def test_changed_candidate(self):
        d=self.build();digest=d["candidate_sha256"];prev=b.preview_export(str(self.candidate),str(self.final),digest)
        self.candidate.write_bytes(triangle_glb()+b"x")
        with self.assertRaises(ValueError):b.export(str(self.candidate),str(self.final),digest,prev["approve_sha"],confirm_create=True)
        self.assertFalse(self.final.exists())
if __name__=="__main__":unittest.main()
